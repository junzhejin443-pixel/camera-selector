"""Build SpreadsheetML + openpyxl xlsx from clean JSON. Run when shell available."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.ioindustries.adapter import write_xlsx  # noqa: E402

JPATH = _ROOT / "storage" / "clean" / "ioindustries_cameras.json"
DESKTOP = Path(r"C:\Users\22082\Desktop")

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
    ("fps", "满幅帧率"),
    ("fps_text", "帧率原文"),
    ("interface", "接口"),
    ("shutter", "快门"),
    ("color", "颜色"),
    ("sensor_raw", "传感器原文"),
    ("url", "产品页"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def cell(v) -> str:
    if v is None or v == "":
        return '<Cell ss:StyleID="Cell"><Data ss:Type="String"></Data></Cell>'
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<Cell ss:StyleID="Cell"><Data ss:Type="Number">{v}</Data></Cell>'
    s = html.escape(str(v), quote=False)
    return f'<Cell ss:StyleID="Cell"><Data ss:Type="String">{s}</Data></Cell>'


def to_ssml(rows: list[dict]) -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        " <Styles>",
        '  <Style ss:ID="Header"><Font ss:Bold="1" ss:Color="#FFFFFF"/>'
        '<Interior ss:Color="#2874A6" ss:Pattern="Solid"/>'
        '<Alignment ss:Horizontal="Center"/></Style>',
        '  <Style ss:ID="Cell"><Alignment ss:Vertical="Center" ss:WrapText="1"/></Style>',
        " </Styles>",
        ' <Worksheet ss:Name="IO_Industries"><Table>',
    ]
    hdr = "".join(
        f'<Cell ss:StyleID="Header"><Data ss:Type="String">{html.escape(t)}</Data></Cell>'
        for _, t in COLS
    )
    parts.append(f"  <Row>{hdr}</Row>")
    for r in rows:
        parts.append("  <Row>" + "".join(cell(r.get(k)) for k, _ in COLS) + "</Row>")
    parts.append(" </Table></Worksheet></Workbook>")
    return "\n".join(parts)


def main() -> None:
    rows = json.loads(JPATH.read_text(encoding="utf-8"))
    write_xlsx(rows)  # proper openpyxl OOXML
    print(f"[done] openpyxl xlsx {len(rows)}", flush=True)


if __name__ == "__main__":
    main()
