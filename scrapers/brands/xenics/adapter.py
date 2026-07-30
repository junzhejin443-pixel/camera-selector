"""
Xenics (Exosens) SWIR area-scan camera adapter.

Source: https://www.exosens.com/products/ (Bobcat / Wildcat / Cheetah families)
Curated from official Technical Information + Product Selector Guide (2026-07).

Usage:
  python -m scrapers.brands.xenics.adapter
  python -m scrapers.brands.xenics.adapter --curated-only
"""
from __future__ import annotations

import argparse
import csv
import json
import re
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
SOURCE = "exosens.com Xenics SWIR product pages (selector + tech table)"

# (model, series, res_w, res_h, pixel_um, fps, interface, wavelength, part_no, url_path, remark)
AREA: list[tuple[Any, ...]] = [
    # Bobcat 320
    ("Bobcat 320 CL 100", "Bobcat", 320, 256, 20.0, 100.0, "CL", "900-1700nm", "XEN-000584", "/products/bobcat", None),
    ("Bobcat 320 CL 400", "Bobcat", 320, 256, 20.0, 400.0, "CL", "900-1700nm", "XEN-000526", "/products/bobcat", None),
    ("Bobcat 320 GigE 100", "Bobcat", 320, 256, 20.0, 100.0, "GigE", "900-1700nm", "XEN-000583", "/products/bobcat", None),
    ("Bobcat 320 GigE 400", "Bobcat", 320, 256, 20.0, 400.0, "GigE", "900-1700nm", "XEN-000524", "/products/bobcat", None),
    ("Bobcat 320 TE0 GigE 400", "Bobcat", 320, 256, 20.0, 400.0, "GigE", "900-1700nm", "XEN-000730", "/products/bobcat", "TE0"),
    ("Bobcat 320 WL GigE 400", "Bobcat", 320, 256, 20.0, 400.0, "GigE", "900-1700nm", "XEN-000731", "/products/bobcat", "windowless; laser beam analysis"),
    ("Bobcat+ 320 GigE 400", "Bobcat+", 320, 256, 20.0, 400.0, "GigE", "900-1700nm", "XEN-000732", "/products/bobcat", None),
    ("Bobcat+ 320 GigE vSWIR 400", "Bobcat+", 320, 256, 20.0, 400.0, "GigE", "400-1700nm", "XEN-000738", "/products/bobcat", "vSWIR"),
    ("Bobcat 320 CL Gated", "Bobcat Gated", 320, 256, 20.0, 400.0, "CL", "900-1700nm", "XEN-000585", "/products/bobcat", "100 ns gated"),
    ("Bobcat 320 GigE Gated", "Bobcat Gated", 320, 256, 20.0, 400.0, "GigE", "900-1700nm", "XEN-000525", "/products/bobcat", "100 ns gated"),
    # Bobcat 640
    ("Bobcat 640 CL", "Bobcat", 640, 512, 20.0, 100.0, "CL", "900-1700nm", "XEN-000297", "/products/bobcat", None),
    ("Bobcat 640 CL vSWIR", "Bobcat", 640, 512, 20.0, 100.0, "CL", "400-1700nm", "XEN-000140", "/products/bobcat", "vSWIR"),
    ("Bobcat 640 GigE", "Bobcat", 640, 512, 20.0, 100.0, "GigE", "900-1700nm", "XEN-000298", "/products/bobcat", None),
    ("Bobcat 640 GigE vSWIR", "Bobcat", 640, 512, 20.0, 100.0, "GigE", "400-1700nm", "XEN-000139", "/products/bobcat", "vSWIR"),
    # Wildcat 640
    ("Wildcat 640 CL 100", "Wildcat", 640, 512, 20.0, 110.0, "CL", "900-1700nm", "XEN-000676", "/products/wildcatwildcat", "max ~110 Hz class"),
    ("Wildcat 640 U3V 100", "Wildcat", 640, 512, 20.0, 110.0, "USB3", "900-1700nm", "XEN-000662", "/products/wildcatwildcat", None),
    ("Wildcat 640 CL 200", "Wildcat", 640, 512, 20.0, 220.0, "CL", "900-1700nm", "XEN-000680", "/products/wildcatwildcat", None),
    ("Wildcat 640 U3V 200", "Wildcat", 640, 512, 20.0, 220.0, "USB3", "900-1700nm", "XEN-000679", "/products/wildcatwildcat", None),
    ("Wildcat+ 640 CL 300", "Wildcat+", 640, 512, 20.0, 300.0, "CL", "900-1700nm", "XEN-000874", "/products/wildcatwildcat", "low noise ~45e-"),
    ("Wildcat+ 640 U3V 300", "Wildcat+", 640, 512, 20.0, 300.0, "USB3", "900-1700nm", "XEN-000873", "/products/wildcatwildcat", None),
    ("Wildcat+ 640 TE0 CL 200", "Wildcat+", 640, 512, 20.0, 220.0, "CL", "900-1700nm", "XEN-000721", "/products/wildcatwildcat", "TE0"),
    ("Wildcat+ 640 TE0 U3V 200", "Wildcat+", 640, 512, 20.0, 220.0, "USB3", "900-1700nm", "XEN-000719", "/products/wildcatwildcat", "TE0"),
    ("Wildcat+ 640 WL CL 200", "Wildcat+", 640, 512, 20.0, 220.0, "CL", "900-1700nm", "XEN-000722", "/products/wildcatwildcat", "windowless"),
    ("Wildcat+ 640 WL U3V 200", "Wildcat+", 640, 512, 20.0, 220.0, "USB3", "900-1700nm", "XEN-000720", "/products/wildcatwildcat", "windowless"),
    ("Wildcat+ 1280 CL", "Wildcat+", 1280, 1024, 5.0, 120.0, "CL", "400-1700nm", "XEN-000814", "/products/wildcatwildcat", "megapixel SWIR"),
    ("Wildcat+ 1280 U3V", "Wildcat+", 1280, 1024, 5.0, 120.0, "USB3", "400-1700nm", "XEN-000815", "/products/wildcatwildcat", "megapixel SWIR"),
    # Cheetah
    ("Cheetah 640 TE1 400", "Cheetah", 640, 512, 20.0, 400.0, "CL", "900-1700nm", "XEN-000175", "/products/cheetah", "TE1"),
    ("Cheetah 640 TE1 400 vSWIR", "Cheetah", 640, 512, 20.0, 400.0, "CL", "500-1700nm", "XEN-000045", "/products/cheetah", "vSWIR"),
    ("Cheetah 640 TE1 800", "Cheetah", 640, 512, 20.0, 800.0, "CL", "900-1700nm", "XEN-000577", "/products/cheetah", "TE1"),
    ("Cheetah 640 TE1 800 vSWIR", "Cheetah", 640, 512, 20.0, 800.0, "CL", "500-1700nm", "XEN-000578", "/products/cheetah", "vSWIR"),
    ("Cheetah 640 TE1 1700", "Cheetah", 640, 512, 20.0, 1700.0, "CL", "900-1700nm", "XEN-000176", "/products/cheetah", "TE1 high-speed"),
    ("Cheetah 640 TE1 1700 vSWIR", "Cheetah", 640, 512, 20.0, 1700.0, "CL", "500-1700nm", "XEN-000046", "/products/cheetah", "vSWIR"),
    ("Cheetah 640 TE3", "Cheetah", 640, 512, 20.0, 110.0, "CL", "900-1700nm", "XEN-000271", "/products/cheetah", "TE3 ~111 Hz"),
    ("Cheetah+ 640 CXP OEM 1700", "Cheetah+", 640, 512, 20.0, 1700.0, "CXP", "900-1700nm", "XEN-000946", "/products/cheetah", "OEM"),
    ("Cheetah+ 640 CXP CAM 1700", "Cheetah+", 640, 512, 20.0, 1700.0, "CXP", "900-1700nm", "XEN-000947", "/products/cheetah", "CAM"),
]


def curated_rows() -> list[dict[str, Any]]:
    today = date.today().isoformat()
    out: list[dict[str, Any]] = []
    for model, series, rw, rh, px, fps, iface, wl, pn, path, remark in AREA:
        mp = round(rw * rh / 1e6, 3)
        out.append(
            {
                "model": model,
                "brand": "Xenics",
                "brand_en": "Xenics / Exosens",
                "series": series,
                "category": "SWIR",
                "scan_type": "area-scan",
                "product_name": model,
                "part_number": pn,
                "sensor": "InGaAs",
                "sensor_raw": "InGaAs photodiode array + CTIA ROIC",
                "chip_vendor_guess": "Xenics",
                "res_w": rw,
                "res_h": rh,
                "res_text": f"{rw}x{rh}",
                "pixel_um": px,
                "optical_format": None,
                "shutter": None,
                "color": "SWIR",
                "color_zh": "SWIR",
                "wavelength": wl,
                "mp": mp,
                "fps": fps,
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
    ("part_number", "料号"),
    ("sensor", "传感器"),
    ("res_w", "分辨率宽"),
    ("res_h", "分辨率高"),
    ("res_text", "分辨率"),
    ("pixel_um", "像元_um"),
    ("wavelength", "波段"),
    ("color", "颜色"),
    ("mp", "像素数_MP"),
    ("fps", "帧率_fps"),
    ("interface", "接口"),
    ("lens_mount", "镜头接口"),
    ("url", "产品页"),
    ("status", "数据状态"),
    ("source", "来源"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def write_xlsx(path: Path, rows: list[dict[str, Any]], title: str) -> None:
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

    sum_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>',
        f'<row r="1">{_cell_xml("A1", title)}</row>',
        f'<row r="2">{_cell_xml("A2", f"机型数量: {len(rows)}")}</row>',
        f'<row r="3">{_cell_xml("A3", "来源: exosens.com (Xenics SWIR)")}</row>',
        f'<row r="5">{_cell_xml("A5", "系列分布")}</row>',
    ]
    ri = 6
    for k, v in Counter(r.get("series") for r in rows).most_common():
        sum_parts.append(
            f'<row r="{ri}">{_cell_xml(f"A{ri}", k)}{_cell_xml(f"B{ri}", v)}</row>'
        )
        ri += 1
    sum_parts.append("</sheetData></worksheet>")
    summary = "".join(sum_parts)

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
    <sheet name="Xenics面阵" sheetId="1" r:id="rId1"/>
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
        z.writestr("xl/worksheets/sheet2.xml", summary)
    print(f"[out] {path}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "xenics_cameras.json"
    cpath = CLEAN_DIR / "xenics_cameras.csv"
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
    (RAW_DIR / "import_meta.json").write_text(
        json.dumps(
            {
                "brand": "Xenics",
                "count": len(rows),
                "kind": "area",
                "source": SOURCE,
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    write_xlsx(CLEAN_DIR / "xenics_cameras.xlsx", rows, "Xenics — SWIR 面阵 (Bobcat/Wildcat/Cheetah)")
    try:
        write_xlsx(DESKTOP / "Xenics_面阵相机列表.xlsx", rows, "Xenics — SWIR 面阵")
    except OSError as e:
        write_xlsx(DESKTOP / "Xenics_面阵相机列表_新.xlsx", rows, "Xenics — SWIR 面阵")
        print(f"[warn] desktop: {e}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Xenics SWIR area-scan adapter")
    ap.add_argument("--curated-only", action="store_true", default=True)
    args = ap.parse_args()
    rows = curated_rows()
    print(
        f"[stats] n={len(rows)} "
        f"series={Counter(r.get('series') for r in rows).most_common()}",
        flush=True,
    )
    write_outputs(rows)


if __name__ == "__main__":
    main()
