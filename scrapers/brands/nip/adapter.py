"""
NIP Co., Ltd. (앤아이피 / New Idea Provider) SWIR camera adapter.

Korean InGaAs PAMINA (area) + TAMINO (linescan).

Usage:
  python -m scrapers.brands.nip.adapter
  python -m scrapers.brands.nip.adapter --from-cache
  python -m scrapers.brands.nip.adapter --linescan-only
  python -m scrapers.brands.nip.adapter --area-only
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

RAW_DIR = _ROOT / "storage" / "raw" / "nip"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Curated from NIP / visionsystem / EC21 / CN dealer specs (2026-07)
PRODUCTS: list[dict[str, Any]] = [
    # PAMINA area SWIR
    {
        "model": "PHK008M300CSW0",
        "scan": "area",
        "series": "PAMINA",
        "family": "SWIR面阵",
        "product_name": "PAMINA QVGA PHK008M300CSW0",
        "res_w": 320,
        "res_h": 256,
        "pixel_um": 30.0,
        "fps": None,
        "interface": "Camera Link",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs/InP FPA",
        "mount": "M42/C",
        "hint": "QVGA entry SWIR; TEC",
    },
    {
        "model": "PHK03M100CSW0",
        "scan": "area",
        "series": "PAMINA",
        "family": "SWIR面阵",
        "product_name": "PAMINA VGA PHK03M100CSW0",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 25.0,
        "fps": 100.0,
        "interface": "Camera Link",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs/InP FPA",
        "mount": "M42/C",
        "hint": "VGA 100fps SWIR; TEC",
    },
    {
        "model": "HK640-F60",
        "scan": "area",
        "series": "PAMINA",
        "family": "SWIR面阵",
        "product_name": "PAMINA HK640-F60",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 25.0,
        "fps": 60.0,
        "interface": "Camera Link/NTSC",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs/InP FPA",
        "mount": "M42/C",
        "optical_format": None,
        "hint": "VGA 60fps CL+NTSC; TEC+fan; FPA 16x12.8mm",
    },
    {
        "model": "HK640-F60-GE",
        "scan": "area",
        "series": "PAMINA",
        "family": "SWIR面阵",
        "product_name": "PAMINA HK640-F60 GigE",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 25.0,
        "fps": 60.0,
        "interface": "GigE",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs/InP FPA",
        "mount": "M42/C",
        "hint": "VGA SWIR GigE dealer listing",
    },
    # TAMINO linescan SWIR
    {
        "model": "THK1K31CSW0",
        "scan": "line",
        "series": "TAMINO",
        "family": "SWIR线阵",
        "product_name": "TAMINO 1K THK1K31CSW0",
        "res_w": 1024,
        "res_h": 1,
        "pixel_um": 25.0,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs FPA line",
        "mount": "M42/C",
        "hint": "1K SWIR line 25um",
    },
    {
        "model": "THK2K10CSW0",
        "scan": "line",
        "series": "TAMINO",
        "family": "SWIR线阵",
        "product_name": "TAMINO 2K THK2K10CSW0",
        "res_w": 2048,
        "res_h": 1,
        "pixel_um": 12.5,
        "line_rate_khz": 10.0,
        "interface": "Camera Link",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs 2K FPA",
        "mount": "M42/C",
        "hint": "2K uncooled max 10kHz",
    },
    {
        "model": "HK2012-L10",
        "scan": "line",
        "series": "TAMINO",
        "family": "SWIR线阵",
        "product_name": "TAMINO HK2012-L10",
        "res_w": 2048,
        "res_h": 1,
        "pixel_um": 12.5,
        "line_rate_khz": 10.0,
        "interface": "Camera Link",
        "wavelength": "0.9-1.7um",
        "sensor": "InGaAs 2K FPA",
        "mount": "M42/C",
        "hint": "2K line commercial name; 62x62x65mm",
    },
]


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    parts: list[str] = []
    if "cameralink" in low or "camera link" in s.lower() or "cl" in low:
        parts.append("Camera Link")
    if "gige" in low or "gigabit" in low or low == "ge":
        parts.append("GigE")
    if "ntsc" in low:
        parts.append("NTSC")
    if "usb" in low:
        parts.append("USB")
    if parts:
        return "/".join(dict.fromkeys(parts))
    return s[:50]


def to_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    is_line = rec.get("scan") == "line"
    res_w, res_h = rec.get("res_w"), rec.get("res_h")
    mp = None
    if res_w and res_h and res_h > 1:
        mp = round(res_w * res_h / 1e6, 3)

    if is_line:
        res_text = f"{res_w} pixels" if res_w else None
        category = "线阵"
    else:
        res_text = f"{res_w}x{res_h}" if res_w and res_h else None
        category = "面阵工业相机"

    remarks = []
    if rec.get("wavelength"):
        remarks.append(f"波长={rec['wavelength']}")
    if rec.get("hint"):
        remarks.append(rec["hint"])

    return {
        "model": rec.get("model"),
        "brand": "NIP",
        "brand_en": "NIP Co., Ltd. (앤아이피)",
        "series": rec.get("series"),
        "category": category,
        "product_name": rec.get("product_name") or rec.get("model"),
        "family": rec.get("family"),
        "sensor": rec.get("sensor"),
        "sensor_raw": rec.get("sensor") or "InGaAs",
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": (1 if is_line and res_w else res_h),
        "res_text": res_text,
        "pixel_um": rec.get("pixel_um"),
        "optical_format": rec.get("optical_format"),
        "shutter": None,
        "color": "SWIR",
        "color_zh": "SWIR",
        "mp": mp,
        "fps": rec.get("fps") if not is_line else None,
        "fps_text": f"{rec['fps']} fps" if rec.get("fps") and not is_line else None,
        "max_fps": None,
        "line_rate_khz": rec.get("line_rate_khz") if is_line else None,
        "line_rate_text": (
            f"{rec['line_rate_khz']}kHz" if rec.get("line_rate_khz") and is_line else None
        ),
        "interface": map_interface(rec.get("interface")),
        "lens_mount": rec.get("mount"),
        "qe": None,
        "read_noise": None,
        "dark_current": None,
        "url": rec.get("url") or "http://www.nip.co.kr",
        "docs_url": None,
        "source": "NIP Co., Ltd. / visionsystem.co.kr / EC21 PAMINA",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remarks) if remarks else None,
        **({"scan_type": "line-scan"} if is_line else {}),
    }


def build_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    products = [dict(p) for p in PRODUCTS]
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    area, line = [], []
    for rec in products:
        row = to_row(rec, scraped_at)
        if rec.get("scan") == "line":
            line.append(row)
        else:
            area.append(row)
    return area, line


def load_from_cache() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    path = RAW_DIR / "all_products.json"
    scraped_at = date.today().isoformat()
    if not path.exists():
        return build_rows()
    products = json.loads(path.read_text(encoding="utf-8"))
    area, line = [], []
    for rec in products:
        row = to_row(rec, scraped_at)
        if rec.get("scan") == "line":
            line.append(row)
        else:
            area.append(row)
    return area, line


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        if key not in best:
            best[key] = r
    return sorted(best.values(), key=lambda x: (x.get("series") or "", x.get("model") or ""))


def write_xlsx(rows: list[dict[str, Any]], prefix: str, title: str, desk_name: str) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("fps", "满幅帧率"),
        ("line_rate_khz", "线频_kHz"),
        ("line_rate_text", "线频原文"),
        ("interface", "接口"),
        ("color", "颜色/波段"),
        ("sensor_raw", "传感器原文"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    try:
        wb = Workbook()
        ws = wb.active
        ws.title = title[:31]
        hf = Font(bold=True, color="FFFFFF")
        fill = PatternFill("solid", fgColor="1A5276")
        thin = Border(
            left=Side(style="thin", color="D9D9D9"),
            right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"),
            bottom=Side(style="thin", color="D9D9D9"),
        )
        for col, (_, name) in enumerate(cols, 1):
            cell = ws.cell(1, col, name)
            cell.font = hf
            cell.fill = fill
        for ri, row in enumerate(rows, 2):
            for ci, (key, _) in enumerate(cols, 1):
                cell = ws.cell(ri, ci, row.get(key))
                cell.border = thin
                cell.alignment = Alignment(wrap_text=True, vertical="center")
        for col in range(1, len(cols) + 1):
            letter = get_column_letter(col)
            maxlen = max(
                (len(str(ws.cell(r, col).value or "")) for r in range(1, len(rows) + 2)),
                default=8,
            )
            ws.column_dimensions[letter].width = min(max(maxlen + 2, 8), 48)
        if rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
        ws.freeze_panes = "A2"
        CLEAN_DIR.mkdir(parents=True, exist_ok=True)
        xpath = CLEAN_DIR / f"{prefix}.xlsx"
        wb.save(xpath)
        print(f"[out] {xpath}", flush=True)
        try:
            DESKTOP.mkdir(parents=True, exist_ok=True)
            wb.save(DESKTOP / desk_name)
            print(f"[out] {DESKTOP / desk_name}", flush=True)
        except Exception as e:
            print(f"[warn] desktop: {e}", flush=True)
    except Exception as e:
        print(f"[warn] openpyxl: {e}; SpreadsheetML", flush=True)
        _write_ssml(rows, CLEAN_DIR / f"{prefix}.xlsx", cols)
        try:
            _write_ssml(rows, DESKTOP / desk_name, cols)
        except Exception as de:
            print(f"[warn] desktop ssml: {de}", flush=True)


def _write_ssml(rows: list[dict[str, Any]], path: Path, cols: list[tuple[str, str]]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '<Worksheet ss:Name="NIP"><Table>',
        "<Row>",
    ]
    for _, name in cols:
        lines.append(f'<Cell><Data ss:Type="String">{escape(name)}</Data></Cell>')
    lines.append("</Row>")
    for r in rows:
        lines.append("<Row>")
        for k, _ in cols:
            v = r.get(k)
            if v is None or v == "":
                lines.append("<Cell/>")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                lines.append(f'<Cell><Data ss:Type="Number">{v}</Data></Cell>')
            else:
                lines.append(f'<Cell><Data ss:Type="String">{escape(str(v))}</Data></Cell>')
        lines.append("</Row>")
    lines.append("</Table></Worksheet></Workbook>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[out ssml] {path}", flush=True)


def write_bundle(rows: list[dict[str, Any]], prefix: str, title: str, desk_name: str) -> None:
    rows = dedupe(rows)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    jpath = CLEAN_DIR / f"{prefix}.json"
    cpath = CLEAN_DIR / f"{prefix}.csv"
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
    write_xlsx(rows, prefix, title, desk_name)
    print(f"[series] {dict(Counter(r.get('series') for r in rows))}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="NIP SWIR camera catalog")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--linescan-only", action="store_true")
    ap.add_argument("--area-only", action="store_true")
    args = ap.parse_args()
    if args.from_cache:
        area, line = load_from_cache()
    else:
        area, line = build_rows()
    if args.linescan_only:
        area = []
    if args.area_only:
        line = []
    if area:
        write_bundle(area, "nip_cameras", "NIP面阵", "NIP_面阵相机列表.xlsx")
    if line:
        write_bundle(line, "nip_linescan_cameras", "NIP线阵", "NIP_线阵相机列表.xlsx")
    print(f"[done] area={len(area)} line={len(line)}", flush=True)


if __name__ == "__main__":
    main()
