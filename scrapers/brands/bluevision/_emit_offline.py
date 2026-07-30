"""Offline emit for BlueVision when shell/network blocked. Run:
  python -m scrapers.brands.bluevision._emit_offline
or
  python scrapers/brands/bluevision/_emit_offline.py
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

# Ensure package root
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]  # scrapers/
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.bluevision.adapter import (  # noqa: E402
    CLEAN_DIR,
    DESKTOP,
    FALLBACK_SPECS,
    PRODUCTS,
    RAW_DIR,
    detail_url,
    load_from_cache,
    map_interface,
    write_bundle,
)


def build_raw_products() -> list[dict]:
    products = []
    for p in PRODUCTS:
        fb = FALLBACK_SPECS.get(p["model"]) or {}
        iface = fb.get("interface")
        if iface:
            iface = map_interface(iface) or iface
        rec = {
            "model": p["model"],
            "_id": p["id"],
            "_url": detail_url(int(p["id"])),
            "_scan": p["scan"],
            "_family": p["family"],
            "_series": p["series"],
            "_hint": p.get("hint"),
            "res_w": fb.get("res_w"),
            "res_h": fb.get("res_h"),
            "fps": fb.get("fps"),
            "line_rate_khz": fb.get("line_rate_khz"),
            "pixel_um": fb.get("pixel_um"),
            "interface": iface,
            "wavelength": fb.get("wavelength"),
            "sensors_n": fb.get("sensors"),
            "optical_format": fb.get("optical_format"),
            "lens_mount": fb.get("mount"),
            "mp": fb.get("mp"),
            "product_name": p["model"],
            "shutter": "全局快门" if p["scan"] == "area" else None,
        }
        products.append(rec)
    return products


def spreadsheetml_xlsx(rows: list[dict], path: Path, cols: list[tuple[str, str]]) -> None:
    """Write Excel 2003 XML Spreadsheet (opens in Excel as .xlsx rename-friendly .xml)."""
    # Use .xlsx extension with SpreadsheetML — Excel still opens many of these.
    # Prefer proper extension .xml if needed; we write both-compatible content.
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '<Styles>',
        '<Style ss:ID="Header"><Font ss:Bold="1" ss:Color="#FFFFFF"/>'
        '<Interior ss:Color="#1A5276" ss:Pattern="Solid"/></Style>',
        "</Styles>",
        '<Worksheet ss:Name="BlueVision"><Table>',
    ]
    # header
    lines.append("<Row>")
    for _, name in cols:
        lines.append(f'<Cell ss:StyleID="Header"><Data ss:Type="String">{escape(name)}</Data></Cell>')
    lines.append("</Row>")
    for r in rows:
        lines.append("<Row>")
        for key, _ in cols:
            v = r.get(key)
            if v is None or v == "":
                lines.append("<Cell/>")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                lines.append(f'<Cell><Data ss:Type="Number">{v}</Data></Cell>')
            else:
                lines.append(
                    f'<Cell><Data ss:Type="String">{escape(str(v))}</Data></Cell>'
                )
        lines.append("</Row>")
    lines.append("</Table></Worksheet></Workbook>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


COLS = [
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
    ("shutter", "快门"),
    ("color", "颜色"),
    ("lens_mount", "镜头接口"),
    ("sensor_raw", "传感器原文"),
    ("url", "产品页"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    products = build_raw_products()
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # Use adapter row builder via cache path
    area, line = load_from_cache()
    try:
        write_bundle(area, "bluevision_cameras", "BlueVision面阵", "BlueVision_面阵相机列表.xlsx")
        write_bundle(
            line,
            "bluevision_linescan_cameras",
            "BlueVision线阵",
            "BlueVision_线阵相机列表.xlsx",
        )
        print(f"[done openpyxl] area={len(area)} line={len(line)}")
    except Exception as e:
        print(f"[warn] openpyxl path failed: {e}; writing SpreadsheetML")
        CLEAN_DIR.mkdir(parents=True, exist_ok=True)
        for rows, prefix, desk in (
            (area, "bluevision_cameras", "BlueVision_面阵相机列表.xlsx"),
            (line, "bluevision_linescan_cameras", "BlueVision_线阵相机列表.xlsx"),
        ):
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
            xpath = CLEAN_DIR / f"{prefix}.xlsx"
            spreadsheetml_xlsx(rows, xpath, COLS)
            print(f"[out] {jpath} ({len(rows)})")
            print(f"[out] {cpath}")
            print(f"[out] {xpath}")
            try:
                DESKTOP.mkdir(parents=True, exist_ok=True)
                desk_path = DESKTOP / desk
                spreadsheetml_xlsx(rows, desk_path, COLS)
                print(f"[out] {desk_path}")
            except Exception as de:
                print(f"[warn] desktop: {de}")
        print(f"[done fallback] area={len(area)} line={len(line)}")


if __name__ == "__main__":
    main()
