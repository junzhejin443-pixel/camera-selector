"""
Do3think (度申科技) line-scan camera adapter.

EN WooCommerce Store API:
  GET https://en.do3think.com/wp-json/wc/store/v1/products?category=152

Does NOT overwrite area-scan do3think_cameras.*.

Usage:
  python -m scrapers.brands.do3think.adapter_linescan
  python -m scrapers.brands.do3think.adapter_linescan --from-cache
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

from scrapers.lib.normalize import parse_pixel_um  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.do3think.adapter import (  # noqa: E402
    attrs_to_map,
    color_from,
    normalize_lens,
    shutter_from_sensor_type,
)

BASE = "https://en.do3think.com"
LIST_URL = f"{BASE}/wp-json/wc/store/v1/products"
LINE_CAT = 152

RAW_DIR = _ROOT / "storage" / "raw" / "do3think"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }
)


def series_from(attrs: dict[str, str], name: str, model: str) -> str:
    s = attrs.get("Product Series") or ""
    if s:
        return (
            s.replace(" Series", "")
            .replace(" Line Scan", "")
            .replace("系列", "")
            .strip()
        )
    m = (model or name or "").upper()
    for pref in [
        "DSD",
        "DSX",
        "DSG",
        "DSR",
        "DSL",
        "DS",
    ]:
        if m.startswith(pref):
            return pref
    return "Line"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    low = s.lower().replace(" ", "")
    if "20g" in low or "20gige" in low:
        return "20GigE"
    if "10g" in low or "10gige" in low:
        return "10GigE"
    if "2.5" in low or "2.5g" in low:
        return "2.5GigE"
    if "5g" in low and "gige" in low:
        return "5GigE"
    if "1g" in low or "gige" in low or "gigabit" in low or "network port" in low:
        return "GigE"
    if "cxp" in low or "coax" in low:
        return "CXP"
    if "camera link" in low or low in {"cl"}:
        return "CL"
    if "usb3" in low:
        return "USB3"
    if "fiber" in low or "optical" in low or "光口" in s:
        return "Fiber"
    return s[:40]


def parse_h_resolution(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    s = (
        str(raw)
        .replace("&gt;", ">")
        .replace("&lt;", "<")
        .replace("&#215;", "x")
        .strip()
    )
    if not s or s.upper() in {"N/A", "-"}:
        return None, None, s
    m_wh = re.search(r"(\d+)\s*[x×*]\s*(\d+)", s.replace(",", ""), re.I)
    if m_wh:
        return int(m_wh.group(1)), int(m_wh.group(2)), s
    m_k = re.search(r"([\d.]+)\s*[kK]", s)
    if m_k:
        n = float(m_k.group(1))
        if n in {2, 4, 8, 16}:
            return int(n * 1024), 1, s
        return int(round(n * 1000)), 1, s
    m_num = re.search(r"^(\d{3,6})$", s.replace(",", ""))
    if m_num:
        return int(m_num.group(1)), 1, s
    return None, None, s


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    """
    Shop often uses range buckets: '20K~50K', '>100K', '50~100K' (kHz).
    Store first/lower bound as line_rate_khz when parseable.
    """
    if not raw:
        return None, None
    s = (
        str(raw)
        .replace("&gt;", ">")
        .replace("&lt;", "<")
        .replace("～", "~")
        .replace("—", "-")
        .strip()
    )
    if not s or s.upper() in {"N/A", "-"}:
        return None, s
    # >100K
    m_gt = re.search(r">\s*([\d.]+)\s*[kK]?", s)
    if m_gt:
        try:
            return float(m_gt.group(1)), s
        except ValueError:
            pass
    # 20K~50K or 20~50K
    m_range = re.search(r"([\d.]+)\s*[kK]?\s*[~–\-]\s*([\d.]+)\s*[kK]?", s)
    if m_range:
        try:
            lo, hi = float(m_range.group(1)), float(m_range.group(2))
            # use mid or lo? store lo, keep full text
            return lo, s
        except ValueError:
            pass
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|k)?", s, re.I)
    if m:
        try:
            return float(m.group(1)), s
        except ValueError:
            pass
    return None, s


def category_from_res(res_w: int | None, res_text: str | None, model: str) -> str:
    blob = f"{res_text or ''} {model or ''}".upper()
    if re.search(r"16K|16384", blob) or (res_w and res_w >= 12000):
        return "16K"
    if re.search(r"8K|8192", blob) or (res_w and res_w >= 6000):
        return "8K"
    if re.search(r"4K|4096", blob) or (res_w and res_w >= 3000):
        return "4K"
    if re.search(r"2K|2048", blob) or (res_w and res_w >= 1000):
        return "2K"
    return "线阵"


def map_product(p: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    attrs = attrs_to_map(p.get("attributes"))
    model = (
        attrs.get("Model Number")
        or (p.get("name") or "").split()[0]
        or p.get("sku")
        or ""
    ).strip()
    if not model:
        return None
    name = p.get("name") or ""

    res_raw = attrs.get("Resolution") or ""
    res_w, res_h, res_text = parse_h_resolution(res_raw)
    rate_raw = attrs.get("Line Rate") or attrs.get("Frame Rate") or ""
    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)

    color, color_zh = color_from(attrs.get("Mono/Color"), model)
    sensor_type = attrs.get("Sensor Type")
    sensor = attrs.get("Sensor") or attrs.get("Sensor Model")
    if sensor and not re.search(
        r"IMX|PYTHON|GMAX|AR0|XGS|SC\d|CMV|MT9|NOIP",
        str(sensor),
        re.I,
    ):
        sensor = None

    iface = map_interface(attrs.get("Data Interface") or attrs.get("Interface"))
    series = series_from(attrs, name, model)
    cat = category_from_res(res_w, res_text, model)
    cats = [c.get("name") for c in (p.get("categories") or []) if c.get("name")]

    pixel = parse_pixel_um(attrs.get("Pixel Size"))
    optical = (attrs.get("Optical Size") or "").replace("”", '"').strip() or None
    lens_raw = attrs.get("Lens Mounts")
    if re.search(r"^c$|c-mount|c port|c口", str(lens_raw or ""), re.I):
        lens = "C-mount"
    elif re.search(r"s-mount|m12", str(lens_raw or ""), re.I):
        lens = "S-mount"
    elif re.search(r"m58", str(lens_raw or ""), re.I):
        lens = "M58"
    elif re.search(r"m72", str(lens_raw or ""), re.I):
        lens = "M72"
    elif re.search(r"m42", str(lens_raw or ""), re.I):
        lens = "M42"
    else:
        lens = normalize_lens(lens_raw)

    return {
        "model": model,
        "brand": "度申",
        "brand_en": "Do3Think",
        "series": series,
        "category": cat,
        "scan_type": "line-scan",
        "product_name": name,
        "sensor": sensor,
        "sensor_raw": sensor_type,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h if res_h is not None else 1,
        "res_text": res_text or res_raw or None,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter_from_sensor_type(sensor_type),
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface,
        "lens_mount": lens,
        "url": p.get("permalink"),
        "categories": "; ".join(cats),
        "source": "en.do3think.com/wc/store/v1 category=152",
        "status": "wc_api",
        "scraped_at": scraped_at,
        "remark": "行频多为区间档位(如20K~50K)；中文站型号可能更多",
    }


def fetch_all(category: int = LINE_CAT, per_page: int = 100) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    page = 1
    rows: list[dict[str, Any]] = []
    raw_all: list[dict] = []
    while True:
        url = f"{LIST_URL}?category={category}&per_page={per_page}&page={page}"
        r = SESSION.get(url, timeout=60)
        r.raise_for_status()
        data = r.json()
        (RAW_DIR / f"products_line_p{page}.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        if not isinstance(data, list) or not data:
            break
        print(f"[list] page {page} +{len(data)} total_hdr={r.headers.get('X-WP-Total')}", flush=True)
        raw_all.extend(data)
        for p in data:
            row = map_product(p, scraped_at)
            if row:
                rows.append(row)
        if len(data) < per_page:
            break
        page += 1
        time.sleep(0.3)
    (RAW_DIR / "products_line.json").write_text(
        json.dumps(raw_all, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "products_line.json"
    if not path.exists():
        # try paged files
        pages = sorted(RAW_DIR.glob("products_line_p*.json"))
        items: list[dict] = []
        for p in pages:
            chunk = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(chunk, list):
                items.extend(chunk)
    else:
        items = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for p in items:
        row = map_product(p, scraped_at)
        if row:
            rows.append(row)
    print(f"[cache] rows={len(rows)}", flush=True)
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
    jpath = CLEAN_DIR / "do3think_linescan_cameras.json"
    cpath = CLEAN_DIR / "do3think_linescan_cameras.csv"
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
                "brand": "度申",
                "brand_en": "Do3Think",
                "category": "line-scan",
                "count": len(rows),
                "source": "en.do3think.com wc store category=152",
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
            write_chips(build_index(with_s), prefix="do3think_linescan_sensors")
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
        ("res_h", "垂直(线)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz(下界)"),
        ("line_rate_text", "行频原文"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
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
    ws.title = "度申线阵"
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
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["F"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "度申科技 Do3Think — 工业线阵（英文商城 category=152）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = "数据来自 en.do3think.com 公开规格；行频多为区间档"
    ws2["A9"] = "面阵请用 scrapers.brands.do3think.adapter (category=151)"
    ws2["A11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "分类"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J11"] = "颜色"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 12):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "do3think_linescan_cameras.xlsx"
    out2 = DESKTOP / "度申_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "度申_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Do3Think line-scan adapter")
    ap.add_argument("--category", type=int, default=LINE_CAT)
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = fetch_all(args.category)
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "do3think_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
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
            f"kHz={s.get('line_rate_khz')} rate={s.get('line_rate_text')} "
            f"iface={s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
