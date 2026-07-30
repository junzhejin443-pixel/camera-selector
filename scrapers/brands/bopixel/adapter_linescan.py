"""
博视像元 BOPIXEL line-scan / TDI adapter.

Data: layui table JSON
  GET https://www.bopixel.com/product-high-thread.html?page=1&limit=100

Does NOT overwrite area-scan bopixel_cameras.*.

Usage:
  python -m scrapers.brands.bopixel.adapter_linescan
  python -m scrapers.brands.bopixel.adapter_linescan --from-cache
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

from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.bopixel.adapter import (  # noqa: E402
    map_interface,
    series_from_model,
)

BASE = "https://www.bopixel.com"
API_LINE = f"{BASE}/product-high-thread.html"
RAW_DIR = _ROOT / "storage" / "raw" / "bopixel"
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
        "X-Requested-With": "XMLHttpRequest",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": f"{BASE}/product-high-thread.html",
    }
)


def http_json(url: str, params: dict[str, Any] | None = None, tries: int = 4) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=50)
            r.raise_for_status()
            ct = r.headers.get("content-type", "")
            if "json" not in ct and not r.text.strip().startswith("{"):
                raise RuntimeError(f"not json: {ct} {r.text[:80]!r}")
            return r.json()
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    raise RuntimeError(f"JSON GET failed {url} {params}: {last}")


def fetch_paginated(url: str, limit: int = 100) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    total: int | None = None
    while page <= 20:
        data = http_json(url, {"page": page, "limit": limit})
        chunk = data.get("data") or []
        if not isinstance(chunk, list):
            break
        count = data.get("count")
        try:
            total = int(count) if count is not None else total
        except (TypeError, ValueError):
            pass
        print(f"  page={page} n={len(chunk)} count={count}", flush=True)
        if not chunk:
            break
        rows.extend(chunk)
        if total is not None and len(rows) >= total:
            break
        if len(chunk) < limit:
            break
        page += 1
        time.sleep(0.25)
    return rows


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s.upper() in {"N/A", "-", "—"}:
        return None, s
    m = re.search(r"([\d.,]+)\s*(k\s*hz|khz|mhz|hz|k)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "mhz":
        val = val * 1000.0
    elif unit in {"k", "khz", ""} or unit is None:
        # bare "1MHz" handled above; "120Khz" has khz; "1MHz" is mhz
        if unit == "" and val >= 1000:
            # unlikely
            pass
        elif unit in {"k", "khz", ""}:
            pass  # already kHz
    elif unit == "hz" and val >= 1000:
        val = val / 1000.0
    # special: 1MHz written as 1MHz
    if re.search(r"\d\s*m\s*hz", s, re.I) or re.search(r"\dMHz", s, re.I):
        m2 = re.search(r"([\d.]+)\s*m\s*hz", s, re.I)
        if m2:
            val = float(m2.group(1)) * 1000.0
    return val, s


def parse_hxv(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    s = (
        str(raw)
        .replace("×", "x")
        .replace("X", "x")
        .replace("*", "x")
        .replace("（", "(")
        .replace("）", ")")
    )
    s = re.sub(r"\s+", " ", s).strip()
    # 9072x288(256+32) → take 9072x288
    m = re.search(r"(\d+)\s*x\s*(\d+)", s, re.I)
    if m:
        return int(m.group(1)), int(m.group(2)), s
    return None, None, s


def parse_res_label(raw: str | None) -> tuple[int | None, str | None]:
    """4K / 8k / 16K / 9k marketing labels."""
    if not raw:
        return None, None
    s = str(raw).strip()
    m = re.search(r"([\d.]+)\s*[kK]", s)
    if m:
        n = float(m.group(1))
        if n in {2, 4, 8, 16}:
            return int(n * 1024), s
        return int(round(n * 1000)), s
    return None, s


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    if raw:
        c = normalize_color(raw)
        if c == "Mono":
            return "Mono", "黑白"
        if c == "Color":
            return "Color", "彩色"
        if c in {"SWIR", "NIR", "UV"}:
            return c, c
        low = raw.lower()
        if "mono" in low:
            return "Mono", "黑白"
        if "color" in low or "colour" in low:
            return "Color", "彩色"
    mu = (model or "").upper()
    if "SWIR" in mu or "INGAAS" in mu:
        return "SWIR", "SWIR"
    if re.search(r"GC|[-_]C\d|COLOR", mu):
        return "Color", "彩色"
    if re.search(r"GM|[-_]M\d|MONO", mu):
        return "Mono", "黑白"
    return None, None


def map_lens(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    if re.search(r"^c$|c-mount|c口", s, re.I):
        return "C-mount"
    if re.search(r"m42", s, re.I):
        return "M42"
    if re.search(r"m58", s, re.I):
        return "M58"
    if re.search(r"m72", s, re.I):
        return "M72"
    return s[:40]


def category_from(res_w: int | None, res_h: int | None, res_label: str | None, model: str) -> str:
    blob = f"{res_label or ''} {model or ''}".upper()
    tdi = bool(res_h and res_h >= 32) or bool(re.search(r"TD|TDI", model or "", re.I))
    if re.search(r"16K|16384", blob) or (res_w and res_w >= 12000):
        return "TDI-16K" if tdi else "16K"
    if re.search(r"9K|9072", blob) or (res_w and 8800 <= res_w <= 9500):
        return "TDI-9K" if tdi else "9K"
    if re.search(r"8K|8192|8208", blob) or (res_w and res_w >= 6000):
        return "TDI-8K" if tdi else "8K"
    if re.search(r"4K|4096", blob) or (res_w and res_w >= 3000):
        return "TDI-4K" if tdi else "4K"
    if re.search(r"2K|2048", blob) or (res_w and res_w >= 1000):
        return "TDI-2K" if tdi else "2K"
    return "线阵"


def series_line(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("BL-GM") and "TD" in m:
        return "BL-TDI"
    if m.startswith("BL-GC"):
        return "BL-Color"
    if m.startswith("BL-GM"):
        return "BL-Mono"
    if m.startswith("BL-"):
        return "BL"
    if "SWIR" in m:
        return "SWIR"
    return series_from_model(model)


def row_from_api(item: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    model = (item.get("title") or "").strip()
    if not model:
        return None
    # skip pure placeholders without model code
    if not re.search(r"[A-Z]{2,}", model) and "SWIR" not in model.upper():
        return None

    res_w, res_h, res_text = parse_hxv(item.get("hxv"))
    label_w, label_text = parse_res_label(item.get("resolution2"))
    if res_w is None and label_w is not None:
        res_w = label_w
        res_text = label_text or res_text
        res_h = res_h or 1
    elif res_text is None and label_text:
        res_text = label_text

    line_rate_khz, line_rate_text = parse_line_rate(item.get("frame"))
    color, color_zh = map_color(item.get("colour"), model)
    if "SWIR" in model.upper() or "InGaAs" in str(item.get("cmos") or ""):
        color, color_zh = "SWIR", "SWIR"

    sensor = (item.get("cmos") or "").strip() or None
    if sensor and sensor.upper() in {"N/A", "-", "NONE"}:
        sensor = None
    if sensor and not re.search(r"[A-Za-z]", sensor):
        sensor = None

    remarks = item.get("remarks")
    iface = map_interface(model, remarks, None)
    # QSFP in remarks
    if remarks and re.search(r"QSFP", str(remarks), re.I):
        iface = "QSFP28"

    pixel = None
    um = item.get("um")
    if um:
        s = str(um).replace("×", "x").replace("X", "x")
        m = re.search(r"([\d.]+)", s)
        if m:
            try:
                pixel = float(m.group(1))
            except ValueError:
                pixel = parse_pixel_um(str(um))

    series = series_line(model)
    cat = category_from(res_w, res_h, item.get("resolution2"), model)
    scan_type = "line-scan"
    if res_h and res_h >= 32:
        scan_type = "TDI"
    elif res_h and res_h > 1:
        scan_type = "multi-line"
    if color == "SWIR":
        scan_type = "SWIR-line"

    pid = item.get("id")
    url = f"{BASE}/product-speed-model/{pid}.html" if pid else API_LINE

    return {
        "model": model,
        "brand": "博视像元",
        "brand_en": "BOPIXEL",
        "series": series,
        "category": cat,
        "scan_type": scan_type,
        "product_name": model,
        "sensor": sensor,
        "sensor_raw": item.get("cmos"),
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text or item.get("resolution2"),
        "pixel_um": pixel,
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface,
        "lens_mount": map_lens(item.get("lensInterface")),
        "url": url,
        "docs_url": None,
        "source": "bopixel.com/product-high-thread.html JSON",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": remarks,
        "api_id": pid,
    }


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    print(f"[line] {API_LINE}", flush=True)
    raw = fetch_paginated(API_LINE)
    (RAW_DIR / "api_high_thread.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = [r for r in (row_from_api(x, scraped_at) for x in raw) if r]
    print(f"[line] mapped {len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "api_high_thread.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("data") or []
    rows = [r for r in (row_from_api(x, scraped_at) for x in raw) if r]
    print(f"[cache] {len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dups = 0
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        out.append(r)
    if dups:
        print(f"[dedupe] dropped {dups} → {len(out)}", flush=True)
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "bopixel_linescan_cameras.json"
    cpath = CLEAN_DIR / "bopixel_linescan_cameras.csv"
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
                "brand": "BOPIXEL",
                "brand_zh": "博视像元",
                "category": "line-scan",
                "count": len(rows),
                "source": "product-high-thread.html",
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
            write_chips(build_index(with_s), prefix="bopixel_linescan_sensors")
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
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线/TDI)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "博视像元线阵"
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
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["X"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "博视像元 BOPIXEL — 高速线阵 / TDI（product-high-thread）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A9"] = "数据来源: bopixel.com/product-high-thread.html JSON"
    ws2["A10"] = "面阵请用 scrapers.brands.bopixel.adapter"
    ws2["A12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "分类"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J12"] = "颜色"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 13):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "bopixel_linescan_cameras.xlsx"
    out2 = DESKTOP / "博视像元_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "博视像元_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="BOPIXEL line-scan / TDI adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = fetch_all()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "bopixel_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print("[summary] scan_type", Counter(r.get("scan_type") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))}",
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
