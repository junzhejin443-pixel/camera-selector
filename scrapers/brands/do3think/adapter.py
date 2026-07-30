"""
Do3think (度申科技) area-scan camera adapter.

Uses EN WooCommerce Store API:
  https://en.do3think.com/wp-json/wc/store/v1/products?category=151

Usage:
  python -m scrapers.brands.do3think.adapter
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
    normalize_interface,
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://en.do3think.com"
LIST_URL = f"{BASE}/wp-json/wc/store/v1/products"
AREA_CAT = 151

RAW_DIR = _ROOT / "storage" / "raw" / "do3think"
CLEAN_DIR = _ROOT / "storage" / "clean"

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


def attrs_to_map(attrs: list[dict] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for a in attrs or []:
        name = (a.get("name") or "").strip()
        terms = a.get("terms") or []
        if not name or not terms:
            continue
        # prefer non-taxonomy rich attributes first; last write may override
        val = terms[0].get("name") or terms[0].get("slug") or ""
        val = (
            str(val)
            .replace("&gt;", ">")
            .replace("&lt;", "<")
            .replace("&#215;", "x")
            .strip()
        )
        # keep first detailed value; don't overwrite detailed with short filter tags
        if name in out:
            # prefer longer value
            if len(val) <= len(out[name]):
                continue
        out[name] = val
    return out


def shutter_from_sensor_type(v: str | None) -> str | None:
    if not v:
        return None
    low = v.lower()
    if "global" in low and "rolling" in low:
        return "Global & Rolling"
    if "global" in low:
        return "Global"
    if "rolling" in low:
        return "Rolling"
    return None


def color_from(v: str | None, model: str) -> tuple[str | None, str | None]:
    if v:
        low = v.lower()
        if "mono" in low or "黑白" in v:
            return "Mono", "黑白"
        if "color" in low or "colour" in low or "彩色" in v:
            return "Color", "彩色"
        if "nir" in low:
            return "NIR", "近红外"
    m = (model or "").upper()
    # DS2502M / MGS230M-H2 / RGS2500-H2 color without M
    if re.search(r"\dM(?:-|$|H)", m) or m.endswith("M"):
        return "Mono", "黑白"
    if re.search(r"\dC(?:-|$|H)", m) or (not re.search(r"M", m.split("-")[0][-1:] if m else "")):
        # color models often lack trailing M: MGS230-H2
        if re.search(r"[A-Z]+\d+-H", m) and "M-H" not in m and not re.search(r"\dM-", m):
            return "Color", "彩色"
    return None, None


def normalize_lens(v: str | None) -> str | None:
    if not v:
        return None
    s = v.strip()
    if re.search(r"^c$|c-mount|c口", s, re.I):
        return "C-mount"
    if re.search(r"cs", s, re.I):
        return "CS-mount"
    if re.search(r"m12|s-mount", s, re.I):
        return "S-mount"
    if re.search(r"m58", s, re.I):
        return "M58"
    if re.search(r"m\d+", s, re.I):
        return s.upper()
    return s


def series_from(attrs: dict[str, str], name: str, model: str) -> str:
    s = attrs.get("Product Series") or ""
    if s:
        return s.replace(" Series", "").replace("系列", "").strip()
    m = (model or name or "").upper()
    for pref in [
        "MGV",
        "MGS",
        "M3ST",
        "M3S",
        "M2S",
        "RGS",
        "XGS",
        "DXS",
        "U3P",
        "SGC",
        "SUC",
        "DSD",
        "DSV",
        "DSX",
        "DSG",
        "DS",
    ]:
        if m.startswith(pref):
            return pref
    return "Area"


def map_product(p: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    attrs = attrs_to_map(p.get("attributes"))
    model = (
        attrs.get("Model Number")
        or (p.get("name") or "").split()[0]
        or p.get("sku")
        or ""
    ).strip()
    name = p.get("name") or ""
    res_raw = attrs.get("Resolution") or ""
    # skip coarse filter tags like >20MP if detailed res missing
    res_w = res_h = res_text = None
    if re.search(r"\d+\s*[x×*]\s*\d+", res_raw):
        res_w, res_h, res_text = parse_resolution_hv(res_raw.replace("×", "x"))

    fps_raw = attrs.get("Line Rate") or attrs.get("Frame Rate") or ""
    fps = parse_fps(fps_raw)

    color, color_zh = color_from(attrs.get("Mono/Color"), model)
    sensor_type = attrs.get("Sensor Type")
    # EN shop rarely exposes silicon PN; only accept real PN patterns
    sensor = attrs.get("Sensor") or attrs.get("Sensor Model")
    if sensor and not re.search(
        r"IMX|PYTHON|GMAX|AR0|XGS|SC\d|CMV|MT9|NOIP",
        str(sensor),
        re.I,
    ):
        sensor = None
    if not sensor:
        m = re.search(
            r"\b(IMX\w+|PYTHON[\w-]*|GMAX\w+|AR0\w+|XGS\w+|SC\d\w*|CMV\w+|MT9\w+)\b",
            name + " " + (p.get("description") or ""),
            re.I,
        )
        if m:
            sensor = m.group(1)


    iface = attrs.get("Data Interface") or attrs.get("Interface")
    if iface:
        # Dual USB3.0 etc.
        iface_n = normalize_interface(iface.split(",")[0].strip()) or iface
    else:
        iface_n = None

    series = series_from(attrs, name, model)
    cats = [c.get("name") for c in (p.get("categories") or []) if c.get("name")]

    return {
        "model": model,
        "brand": "度申",
        "series": series,
        "product_name": name,
        "sensor": sensor,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": parse_pixel_um(attrs.get("Pixel Size")),
        "optical_format": (attrs.get("Optical Size") or "").replace("”", '"') or None,
        "shutter": shutter_from_sensor_type(sensor_type),
        "color": color,
        "color_zh": color_zh,
        "mp": round(res_w * res_h / 1e6, 2) if res_w and res_h else None,
        "fps": fps,
        "interface": iface_n,
        "lens_mount": (
        "C-mount"
        if re.search(r"^c$|c-mount|c port|c口", str(attrs.get("Lens Mounts") or ""), re.I)
        else (
            "S-mount"
            if re.search(r"s-mount|m12", str(attrs.get("Lens Mounts") or ""), re.I)
            else (
                "M58"
                if re.search(r"m58", str(attrs.get("Lens Mounts") or ""), re.I)
                else normalize_lens(attrs.get("Lens Mounts"))
            )
        )
    ),
        "url": p.get("permalink"),
        "categories": "; ".join(cats),
        "source": "en.do3think.com/wc/store/v1",
        "status": "wc_api",
        "scraped_at": scraped_at,
        "remark": "Do3think 英文商城公开规格；中文站型号可能更多",
    }


def fetch_all(category: int, per_page: int = 100) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    page = 1
    rows: list[dict[str, Any]] = []
    while True:
        url = f"{LIST_URL}?category={category}&per_page={per_page}&page={page}"
        r = SESSION.get(url, timeout=60)
        r.raise_for_status()
        data = r.json()
        (RAW_DIR / f"products_p{page}.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        if not isinstance(data, list) or not data:
            break
        print(f"[list] page {page} +{len(data)}", flush=True)
        for p in data:
            rows.append(map_product(p, scraped_at))
        if len(data) < per_page:
            break
        page += 1
        time.sleep(0.3)
    return rows


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    deduped = []
    for r in rows:
        m = (r.get("model") or "").upper()
        if not m or m in seen:
            continue
        seen.add(m)
        deduped.append(r)
    rows = deduped

    jpath = CLEAN_DIR / "do3think_cameras.json"
    cpath = CLEAN_DIR / "do3think_cameras.csv"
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
    print(f"[out] {jpath} ({len(rows)})")
    print(f"[out] {cpath}")

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        write_chips(
            build_index([r for r in rows if r.get("sensor")]),
            prefix="do3think_sensors",
        )
    except Exception as e:
        print("[chip]", e)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("res_w", "分辨率宽"),
        ("res_h", "分辨率高"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("mp", "像素数_MP"),
        ("fps", "帧率_fps"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "度申面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="117A65")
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows)+1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["D"].width = 36

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "度申科技 Do3think 面阵工业相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = "数据来自英文商城公开规格；中文站完整型号可能更多"
    ws2["A8"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 9):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "do3think_cameras.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "度申_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}")
    except PermissionError:
        alt = Path(r"C:\Users\22082\Desktop") / "度申_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}")
    print(f"[out] {out1}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", type=int, default=AREA_CAT)
    args = ap.parse_args()
    rows = fetch_all(args.category)
    write_outputs(rows)
    print("[summary] series", Counter(r.get("series") for r in rows).most_common())
    print("[summary] color", Counter(r.get("color") for r in rows))
    print(
        f"[summary] n={len(rows)} res={sum(1 for r in rows if r.get('res_w'))} "
        f"sensor={sum(1 for r in rows if r.get('sensor'))} "
        f"shutter={sum(1 for r in rows if r.get('shutter'))} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"lens={sum(1 for r in rows if r.get('lens_mount'))}"
    )


if __name__ == "__main__":
    main()
