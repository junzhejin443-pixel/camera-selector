"""
Xenics (Exosens) SWIR LINE-SCAN adapter (Lynx / Manx).

Source: https://www.exosens.com/products/lynx and /products/manx
Does NOT overwrite xenics_cameras.* area files.

Usage:
  python -m scrapers.brands.xenics.adapter_linescan
  python -m scrapers.brands.xenics.adapter_linescan --curated-only
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

BASE = "https://www.exosens.com"
RAW_DIR = _ROOT / "storage" / "raw" / "xenics"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")
SOURCE = "exosens.com Lynx/Manx selector + tech table"

# model, series, res_w, pixel_um, pixel_v_um, line_rate_khz, interface, part_no, url_path, remark
LINE: list[tuple[Any, ...]] = [
    # Lynx SQ
    ("Lynx 512 SQ CL", "Lynx SQ", 512, 25.0, 25.0, 40.0, "CL", "XEN-000633", "/products/lynx", "square pixel"),
    ("Lynx 512 SQ GigE", "Lynx SQ", 512, 25.0, 25.0, 40.0, "GigE", "XEN-000309", "/products/lynx", "square pixel"),
    ("Lynx 1024 SQ CL", "Lynx SQ", 1024, 12.5, 12.5, 40.0, "CL", "XEN-000313", "/products/lynx", "square pixel"),
    ("Lynx 1024 SQ GigE", "Lynx SQ", 1024, 12.5, 12.5, 40.0, "GigE", "XEN-000310", "/products/lynx", "square pixel"),
    ("Lynx 2048 SQ CL", "Lynx SQ", 2048, 12.5, 12.5, 10.0, "CL", "XEN-000314", "/products/lynx", "2048 max 10 kHz class"),
    ("Lynx 2048 SQ GigE", "Lynx SQ", 2048, 12.5, 12.5, 10.0, "GigE", "XEN-000311", "/products/lynx", "2048 max 10 kHz class"),
    # Lynx R
    ("Lynx 1024 R CL", "Lynx R", 1024, 12.5, None, 40.0, "CL", "XEN-000431", "/products/lynx", "rectangular pixel"),
    ("Lynx 1024 R GigE", "Lynx R", 1024, 12.5, None, 40.0, "GigE", "XEN-000432", "/products/lynx", "rectangular pixel"),
    ("Lynx 2048 R CL", "Lynx R", 2048, 12.5, None, 10.0, "CL", "XEN-000433", "/products/lynx", "rectangular; 10 kHz class"),
    ("Lynx 2048 R GigE", "Lynx R", 2048, 12.5, None, 10.0, "GigE", "XEN-000434", "/products/lynx", "rectangular; 10 kHz class"),
    # Manx R CXP 130 / 260
    ("Manx 512 R CXP 130", "Manx R", 512, 12.5, 250.0, 128.0, "CXP", "XEN-000657", "/products/manx", "CXP-130 class"),
    ("Manx 1024 R CXP 130", "Manx R", 1024, 12.5, 250.0, 128.0, "CXP", "XEN-000658", "/products/manx", "CXP-130 class"),
    ("Manx 2048 R CXP 130", "Manx R", 2048, 12.5, 250.0, 128.0, "CXP", "XEN-000659", "/products/manx", "CXP-130 class"),
    ("Manx 512 R CXP 260", "Manx R", 512, 12.5, 250.0, 256.0, "CXP", "XEN-000686", "/products/manx", "CXP-260; up to 256 kHz"),
    ("Manx 1024 R CXP 260", "Manx R", 1024, 12.5, 250.0, 256.0, "CXP", "XEN-000687", "/products/manx", "CXP-260; up to 256 kHz"),
    ("Manx 2048 R CXP 260", "Manx R", 2048, 12.5, 250.0, 256.0, "CXP", "XEN-000688", "/products/manx", "CXP-260; up to 256 kHz"),
    # Manx SQ
    ("Manx 512 SQ CXP 130", "Manx SQ", 512, 12.5, 12.5, 128.0, "CXP", "XEN-000651", "/products/manx", "square pixel"),
    ("Manx 1024 SQ CXP 130", "Manx SQ", 1024, 12.5, 12.5, 128.0, "CXP", "XEN-000652", "/products/manx", "square pixel"),
    ("Manx 2048 SQ CXP 130", "Manx SQ", 2048, 12.5, 12.5, 128.0, "CXP", "XEN-000653", "/products/manx", "square pixel"),
    ("Manx 512 SQ CXP 260", "Manx SQ", 512, 12.5, 12.5, 256.0, "CXP", "XEN-000654", "/products/manx", "up to 256 kHz"),
    ("Manx 1024 SQ CXP 260", "Manx SQ", 1024, 12.5, 12.5, 256.0, "CXP", "XEN-000655", "/products/manx", "up to 256 kHz"),
    ("Manx 2048 SQ CXP 260", "Manx SQ", 2048, 12.5, 12.5, 256.0, "CXP", "XEN-000656", "/products/manx", "up to 256 kHz"),
]


def category_from_res(res_w: int) -> str:
    if res_w >= 2000:
        return "2K"
    if res_w >= 1000:
        return "1K"
    return "0.5K"


def curated_rows() -> list[dict[str, Any]]:
    today = date.today().isoformat()
    out: list[dict[str, Any]] = []
    for model, series, rw, px, pxy, rate, iface, pn, path, remark in LINE:
        out.append(
            {
                "model": model,
                "brand": "Xenics",
                "brand_en": "Xenics / Exosens",
                "series": series,
                "category": category_from_res(rw),
                "scan_type": "line-scan",
                "product_name": model,
                "part_number": pn,
                "sensor": "InGaAs",
                "sensor_raw": "InGaAs linear photodiode array + CTIA ROIC",
                "chip_vendor_guess": "Xenics",
                "res_w": rw,
                "res_h": 1,
                "res_text": f"{rw}x1",
                "pixel_um": px,
                "pixel_v_um": pxy,
                "wavelength": "900-1700nm",
                "color": "SWIR",
                "color_zh": "SWIR",
                "mp": None,
                "fps": None,
                "line_rate_khz": rate,
                "line_rate_text": f"{rate} kHz",
                "interface": iface,
                "lens_mount": "C / M42",
                "url": f"{BASE}{path}",
                "status": "curated_official",
                "source": SOURCE,
                "scraped_at": today,
                "remark": remark,
            }
        )
    return out


def _col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell_xml(ref: str, value: Any) -> str:
    if value is None or value == "":
        return f'<c r="{ref}"/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'


COLS = [
    ("model", "型号"),
    ("brand", "品牌"),
    ("series", "系列"),
    ("category", "分类"),
    ("scan_type", "扫描类型"),
    ("part_number", "料号"),
    ("sensor", "传感器"),
    ("res_w", "水平像素"),
    ("res_text", "分辨率"),
    ("pixel_um", "像元_um"),
    ("pixel_v_um", "像元高_um"),
    ("wavelength", "波段"),
    ("color", "颜色"),
    ("line_rate_khz", "行频_kHz"),
    ("interface", "接口"),
    ("lens_mount", "镜头接口"),
    ("url", "产品页"),
    ("status", "数据状态"),
    ("source", "来源"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def write_xlsx(path: Path, rows: list[dict[str, Any]]) -> None:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    cells = [_cell_xml(f"{_col_letter(i)}1", lab) for i, (_, lab) in enumerate(COLS, 1)]
    parts.append(f'<row r="1">{"".join(cells)}</row>')
    for ri, row in enumerate(rows, 2):
        cells = [
            _cell_xml(f"{_col_letter(i)}{ri}", row.get(k)) for i, (k, _) in enumerate(COLS, 1)
        ]
        parts.append(f'<row r="{ri}">{"".join(cells)}</row>')
    parts.append("</sheetData></worksheet>")
    sheet = "".join(parts)
    sum_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        f'<row r="1">{_cell_xml("A1", "Xenics — SWIR 线阵 (Lynx / Manx)")}</row>'
        f'<row r="2">{_cell_xml("A2", f"机型数量: {len(rows)}")}</row>'
        f'<row r="3">{_cell_xml("A3", "来源: exosens.com Lynx + Manx")}</row>'
        "</sheetData></worksheet>"
    )
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    wb = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Xenics线阵" sheetId="1" r:id="rId1"/>
    <sheet name="汇总" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>"""
    wb_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
</Relationships>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/worksheets/sheet2.xml", sum_xml)
    print(f"[out] {path}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("res_w") or 0, r.get("model") or ""))
    jpath = CLEAN_DIR / "xenics_linescan_cameras.json"
    cpath = CLEAN_DIR / "xenics_linescan_cameras.csv"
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
    (RAW_DIR / "import_meta_linescan.json").write_text(
        json.dumps(
            {
                "brand": "Xenics",
                "count": len(rows),
                "kind": "linescan",
                "source": SOURCE,
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    write_xlsx(CLEAN_DIR / "xenics_linescan_cameras.xlsx", rows)
    try:
        write_xlsx(DESKTOP / "Xenics_线阵相机列表.xlsx", rows)
    except OSError as e:
        write_xlsx(DESKTOP / "Xenics_线阵相机列表_新.xlsx", rows)
        print(f"[warn] desktop: {e}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Xenics SWIR line-scan adapter")
    ap.add_argument("--curated-only", action="store_true", default=True)
    args = ap.parse_args()
    rows = curated_rows()
    print(
        f"[stats] n={len(rows)} series={Counter(r.get('series') for r in rows).most_common()}",
        flush=True,
    )
    write_outputs(rows)


if __name__ == "__main__":
    main()
