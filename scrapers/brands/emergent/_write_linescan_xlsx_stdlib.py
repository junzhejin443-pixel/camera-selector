"""Write Emergent linescan xlsx from clean JSON using stdlib only (zipfile + xml)."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
JPATH = ROOT / "storage" / "clean" / "emergent_linescan_cameras.json"
OUT_CLEAN = ROOT / "storage" / "clean" / "emergent_linescan_cameras.xlsx"
OUT_DESK = Path(r"C:\Users\22082\Desktop\Emergent_线阵相机列表.xlsx")

COLS = [
    ("model", "型号"),
    ("brand", "品牌"),
    ("series", "系列"),
    ("category", "分类"),
    ("scan_type", "扫描类型"),
    ("product_name", "产品名称"),
    ("res_w", "水平分辨率"),
    ("res_h", "垂直/级数"),
    ("res_text", "分辨率"),
    ("pixel_um", "像元_um"),
    ("line_rate_khz", "线频_kHz"),
    ("line_rate_text", "线频原文"),
    ("interface", "接口"),
    ("color", "颜色"),
    ("sensor", "传感器"),
    ("sensor_raw", "传感器原文"),
    ("url", "产品页"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def cell_xml(ref: str, value) -> str:
    if value is None or value == "":
        return f'<c r="{ref}"/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    t = escape(str(value))
    return f'<c r="{ref}" t="inlineStr"><is><t>{t}</t></is></c>'


def sheet_xml(rows: list[dict]) -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    # header
    cells = []
    for ci, (_, title) in enumerate(COLS, 1):
        cells.append(cell_xml(f"{col_letter(ci)}1", title))
    parts.append(f'<row r="1">{"".join(cells)}</row>')
    for ri, row in enumerate(rows, 2):
        cells = []
        for ci, (key, _) in enumerate(COLS, 1):
            cells.append(cell_xml(f"{col_letter(ci)}{ri}", row.get(key)))
        parts.append(f'<row r="{ri}">{"".join(cells)}</row>')
    parts.append("</sheetData></worksheet>")
    return "".join(parts)


CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>
"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
"""

WB = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Emergent线阵" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>
"""

WB_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>
"""


def write_xlsx(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", RELS)
        z.writestr("xl/workbook.xml", WB)
        z.writestr("xl/_rels/workbook.xml.rels", WB_RELS)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml(rows))
    print(f"[out] {path}", flush=True)


def main() -> None:
    rows = json.loads(JPATH.read_text(encoding="utf-8"))
    write_xlsx(OUT_CLEAN, rows)
    try:
        write_xlsx(OUT_DESK, rows)
    except Exception as e:
        print(f"[warn] desktop: {e}", flush=True)
    print(f"[done] xlsx rows={len(rows)}", flush=True)


if __name__ == "__main__":
    main()
