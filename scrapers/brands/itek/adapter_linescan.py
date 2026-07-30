"""
埃科光电 (I-TEK) line-scan adapter — official site.

POST https://www.i-tek.cn/list_api_product_camera_filter.php
  c_pid=2, c_id in {25 all, 49 2K, 134 4K, 136 8K, 180 16K, 179 SWIR}

Does NOT overwrite area-scan itek_cameras.*.

Usage:
  python -m scrapers.brands.itek.adapter_linescan
  python -m scrapers.brands.itek.adapter_linescan --from-cache
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_pixel_um, parse_resolution_hv  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.itek.adapter import (  # noqa: E402
    extract_sensor_pn,
    map_color,
    map_interface,
    map_lens,
    map_optical,
    map_shutter,
    params_from_item,
    pick,
    series_from_model,
)

BASE = "https://www.i-tek.cn"
API_URL = f"{BASE}/list_api_product_camera_filter.php"
C_PID = 2
# Prefer full catalog c_id=25; also named subcats for labels if needed
LINE_CATS = [
    (25, "线阵全系列"),
]
# optional subcats (for category tags when not using 25-only)
SUB_CATS = [
    (49, "2K"),
    (134, "4K"),
    (136, "8K"),
    (180, "16K"),
    (179, "SWIR短波红外"),
]

RAW_DIR = _ROOT / "storage" / "raw" / "itek"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": BASE,
        "Referer": f"{BASE}/Product/Camera/LineScanCameras",
    }
)


def http_post(data: dict[str, Any], tries: int = 5) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.post(API_URL, data=data, timeout=60)
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            print(f"  retry {i + 1}/{tries} {type(e).__name__}: {e}", flush=True)
            time.sleep(1.2 + i)
    raise RuntimeError(f"POST failed {API_URL}: {last}")


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    """Parse 最大行频 → first kHz number + full text."""
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—"}:
        return None, s
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "hz" and val >= 1000:
        val = val / 1000.0
    return val, s


def parse_pixel_line(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("*", "x").replace("×", "x").replace("X", "x")
    m = re.search(r"([\d.]+)\s*(?:μm|um|µm)?\s*x", s, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return parse_pixel_um(raw)


def category_from_model(model: str, name: str, cat_label: str) -> str:
    blob = f"{model} {name}".upper()
    if "SWIR" in blob or "短波" in name or re.search(r"TPL|INGAAS", blob):
        return "SWIR短波红外"
    if re.search(r"16K|16384", blob):
        return "16K"
    if re.search(r"8K|8192", blob):
        return "8K"
    if re.search(r"4K|4096", blob):
        return "4K"
    if re.search(r"2K|2048", blob):
        return "2K"
    if cat_label and cat_label != "线阵全系列":
        return cat_label
    # res-based later
    return "线阵"


def map_product(
    item: dict[str, Any],
    cat_id: int,
    cat_label: str,
    scraped_at: str,
) -> dict[str, Any] | None:
    params = params_from_item(item)
    model = pick(params, "型号") or ""
    if not model:
        title = item.get("i_title") or ""
        m = re.search(r"[（(]([A-Z0-9][A-Z0-9./_\-]{3,})[）)]", title, re.I)
        model = m.group(1) if m else ""
    model = model.replace("\\/", "/").strip()
    if not model:
        return None

    res_raw = pick(params, "分辨率")
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(
            res_raw.replace("*", "x").replace("×", "x").replace("X", "x")
        )

    pixel = parse_pixel_line(pick(params, "像素大小", "像元"))
    optical = map_optical(pick(params, "光学尺寸", "靶面"))
    rate_raw = pick(params, "最大行频", "行频")
    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)
    iface = map_interface(pick(params, "数据接口", "接口"))
    sensor_type = pick(params, "传感器类型")
    sensor_pn, sensor_raw = extract_sensor_pn(params)
    shutter = map_shutter(sensor_type, sensor_raw)
    color, color_zh = map_color(pick(params, "图像模式", "颜色"), model)
    band = pick(params, "感光波段") or ""
    name = pick(params, "名称") or (item.get("i_title") or "")
    if (
        "短波" in name
        or "SWIR" in name.upper()
        or "InGaAs" in (sensor_type or "")
        or "INGAAS" in (sensor_type or "").upper()
    ):
        color, color_zh = "SWIR", "SWIR"
    lens = map_lens(pick(params, "镜头接口", "镜头座"))
    cat = category_from_model(model, name, cat_label)
    if res_w and cat == "线阵":
        if res_w >= 12000:
            cat = "16K"
        elif res_w >= 6000:
            cat = "8K"
        elif res_w >= 3000:
            cat = "4K"
        elif res_w >= 1000:
            cat = "2K"
        elif res_w <= 1024 and color == "SWIR":
            cat = "SWIR短波红外"

    href = item.get("href_url") or ""
    if href and href.startswith("/"):
        url = BASE + href
    elif href:
        url = href
    else:
        iid = item.get("i_id")
        url = f"{BASE}/ProductDetail/{iid}" if iid else None

    return {
        "model": model,
        "brand": "埃科",
        "brand_en": "I-TEK",
        "series": series_from_model(model),
        "category": cat,
        "scan_type": "line-scan" if color != "SWIR" else "SWIR-line",
        "product_name": name or item.get("i_title") or model,
        "sensor": sensor_pn,
        "sensor_raw": sensor_raw or sensor_type,
        "chip_vendor_guess": guess_sensor_vendor(sensor_pn) if sensor_pn else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface,
        "lens_mount": lens,
        "spectral_band": band or None,
        "url": url,
        "docs_url": None,
        "product_id": item.get("i_id"),
        "source": "i-tek.cn/list_api_product_camera_filter",
        "status": "online_api",
        "scraped_at": scraped_at,
        "remark": None if sensor_pn else "官网列表多为传感器类型，无芯片PN",
        "module_id": cat_id,
    }


def fetch_category(cat_id: int, cat_label: str, scraped_at: str) -> list[dict[str, Any]]:
    first = http_post(
        {
            "page": 1,
            "c_id": cat_id,
            "c_pid": C_PID,
            "resolution_area": "",
            "sensor": "",
            "color": "",
            "frame_rate": "",
            "data_interface": "",
        }
    )
    total = int(first.get("total_count") or 0)
    pages = int(first.get("count_page") or 1)
    print(f"[cat {cat_id}] {cat_label} total={total} pages={pages}", flush=True)

    raw_items: list[dict] = list(first.get("re_data") or [])
    for page in range(2, pages + 1):
        time.sleep(0.35)
        msg = http_post(
            {
                "page": page,
                "c_id": cat_id,
                "c_pid": C_PID,
                "resolution_area": "",
                "sensor": "",
                "color": "",
                "frame_rate": "",
                "data_interface": "",
            }
        )
        batch = msg.get("re_data") or []
        raw_items.extend(batch)
        print(f"  page {page}/{pages} +{len(batch)} cum={len(raw_items)}", flush=True)

    (RAW_DIR / f"line_cat_{cat_id}.json").write_text(
        json.dumps(raw_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    rows: list[dict[str, Any]] = []
    for item in raw_items:
        row = map_product(item, cat_id, cat_label, scraped_at)
        if row:
            rows.append(row)
    return rows


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    # full catalog via c_id=25
    return fetch_category(25, "线阵全系列", scraped_at)


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "line_cat_25.json"
    if not path.exists():
        # try subcats
        rows: list[dict[str, Any]] = []
        for cid, label in SUB_CATS:
            p = RAW_DIR / f"line_cat_{cid}.json"
            if not p.exists():
                continue
            items = json.loads(p.read_text(encoding="utf-8"))
            for item in items:
                row = map_product(item, cid, label, scraped_at)
                if row:
                    rows.append(row)
        print(f"[cache] subcats rows={len(rows)}", flush=True)
        return rows
    items = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in items:
        row = map_product(item, 25, "线阵全系列", scraped_at)
        if row:
            rows.append(row)
    print(f"[cache] line_cat_25.json n={len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "")).upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in (
                    "res_w",
                    "line_rate_khz",
                    "interface",
                    "pixel_um",
                    "color",
                    "sensor",
                    "lens_mount",
                )
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return sorted(
        best.values(),
        key=lambda x: (x.get("category") or "", x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "itek_linescan_cameras.json"
    cpath = CLEAN_DIR / "itek_linescan_cameras.csv"
    jpath.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with cpath.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[out] {jpath} ({len(rows)})", flush=True)
    print(f"[out] {cpath}", flush=True)

    (RAW_DIR / "linescan_import_meta.json").write_text(
        json.dumps(
            {
                "brand": "埃科",
                "brand_en": "I-TEK",
                "category": "line-scan",
                "count": len(rows),
                "source": "list_api_product_camera_filter.php c_id=25 c_pid=2",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_s = [r for r in rows if r.get("sensor")]
        if with_s:
            write_chips(build_index(with_s), prefix="itek_linescan_sensors")
        else:
            print("[chip] no sensor PN — skip", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线/TDI)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("spectral_band", "感光波段"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "埃科线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for c, (_, lab) in enumerate(cols, 1):
        cell = ws.cell(1, c, lab)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for ri, row in enumerate(rows, 2):
        for c, (k, _) in enumerate(cols, 1):
            cell = ws.cell(ri, c, row.get(k))
            cell.border = thin
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(len(rows), 1) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["F"].width = 36
    ws.column_dimensions["N"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "埃科光电 I-TEK — 工业线阵（含 SWIR）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = f"有镜头口: {sum(1 for r in rows if r.get('lens_mount'))}"
    ws2["A9"] = "数据来源: i-tek.cn list_api_product_camera_filter.php (c_id=25 线阵全系列)"
    ws2["A10"] = "面阵请用 scrapers.brands.itek.adapter"
    ws2["A12"] = "分类分布"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J12"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 13):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "itek_linescan_cameras.xlsx"
    out2 = DESKTOP / "埃科_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "埃科_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="I-TEK 埃科 line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = fetch_all()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "itek_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"lens={sum(1 for r in clean if r.get('lens_mount'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} res={s.get('res_text')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
