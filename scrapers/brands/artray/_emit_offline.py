"""Offline re-emit ARTRAY area-scan from clean JSON (when shell/openpyxl blocked).

Usage:
  python -m scrapers.brands.artray._emit_offline
  python -m scrapers.brands.artray._emit_offline --from-cache
"""
from __future__ import annotations

import csv
import html
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

CLEAN_DIR = _ROOT / "storage" / "clean"
RAW_DIR = _ROOT / "storage" / "raw" / "artray"
DESKTOP = Path(r"C:\Users\22082\Desktop")
JPATH = CLEAN_DIR / "artray_cameras.json"

COLS = [
    ("model", "型号"),
    ("brand", "品牌"),
    ("series", "系列"),
    ("category", "分类"),
    ("sensor", "传感器"),
    ("sensor_raw", "传感器原文"),
    ("chip_vendor_guess", "芯片厂家猜测"),
    ("res_w", "分辨率宽"),
    ("res_h", "分辨率高"),
    ("res_text", "分辨率"),
    ("mp", "像素数_MP"),
    ("pixel_um", "像元_um"),
    ("optical_format", "光学尺寸"),
    ("shutter", "曝光模式"),
    ("color", "颜色"),
    ("color_zh", "彩色黑白"),
    ("fps", "帧率_fps"),
    ("interface", "接口"),
    ("url", "产品页"),
    ("status", "数据状态"),
    ("source", "来源"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def cell_ssml(v) -> str:
    if v is None or v == "":
        return "<Cell/>"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<Cell><Data ss:Type="Number">{v}</Data></Cell>'
    s = html.escape(str(v), quote=False)
    return f'<Cell><Data ss:Type="String">{s}</Data></Cell>'


def write_spreadsheetml(rows: list[dict], path: Path) -> None:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        "<Styles>",
        '<Style ss:ID="Header"><Font ss:Bold="1" ss:Color="#FFFFFF"/>'
        '<Interior ss:Color="#1A5276" ss:Pattern="Solid"/></Style>',
        "</Styles>",
        '<Worksheet ss:Name="ARTRAY面阵"><Table>',
    ]
    parts.append(
        "<Row>"
        + "".join(
            f'<Cell ss:StyleID="Header"><Data ss:Type="String">{html.escape(lab)}</Data></Cell>'
            for _, lab in COLS
        )
        + "</Row>"
    )
    for r in rows:
        parts.append("<Row>" + "".join(cell_ssml(r.get(k)) for k, _ in COLS) + "</Row>")
    # summary sheet
    parts.append("</Table></Worksheet>")
    cat = Counter(r.get("category") for r in rows)
    iface = Counter(r.get("interface") for r in rows)
    parts.append('<Worksheet ss:Name="汇总"><Table>')
    parts.append(
        f'<Row><Cell><Data ss:Type="String">{html.escape("ARTRAY — 面阵/特种相机（已排除线扫）")}</Data></Cell></Row>'
    )
    parts.append(
        f'<Row><Cell><Data ss:Type="String">机型数量(去重): {len(rows)}</Data></Cell></Row>'
    )
    parts.append(
        f'<Row><Cell><Data ss:Type="String">有分辨率: {sum(1 for r in rows if r.get("res_w"))}</Data></Cell></Row>'
    )
    parts.append(
        f'<Row><Cell><Data ss:Type="String">有传感器: {sum(1 for r in rows if r.get("sensor"))}</Data></Cell></Row>'
    )
    parts.append(
        f'<Row><Cell><Data ss:Type="String">有接口: {sum(1 for r in rows if r.get("interface"))}</Data></Cell></Row>'
    )
    parts.append('<Row><Cell><Data ss:Type="String">分类分布</Data></Cell></Row>')
    for k, v in cat.most_common():
        parts.append(
            f"<Row>{cell_ssml(k)}{cell_ssml(v)}</Row>"
        )
    parts.append('<Row><Cell><Data ss:Type="String">接口分布</Data></Cell></Row>')
    for k, v in iface.most_common():
        parts.append(f"<Row>{cell_ssml(k)}{cell_ssml(v)}</Row>")
    parts.append("</Table></Worksheet></Workbook>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")
    print(f"[out] {path}", flush=True)


def reparse_from_cache() -> list[dict]:
    from scrapers.brands.artray.adapter import (  # noqa: WPS433
        parse_table_rows,
        write_outputs,
    )

    series = json.loads((RAW_DIR / "series_pages.json").read_text(encoding="utf-8"))
    rows: list[dict] = []
    for url in series:
        slug = url.rstrip("/").split("/")[-1]
        cache = RAW_DIR / f"series_{slug}"
        if not cache.exists() or cache.stat().st_size < 3000:
            print(f"[skip] no cache {slug}", flush=True)
            continue
        html_text = cache.read_text(encoding="utf-8", errors="replace")
        part = parse_table_rows(html_text, url)
        print(f"[parse] {slug} rows={len(part)}", flush=True)
        rows.extend(part)
    write_outputs(rows)
    return json.loads(JPATH.read_text(encoding="utf-8"))


def reemit_only(rows: list[dict]) -> None:
    today = date.today().isoformat()
    for r in rows:
        r["scraped_at"] = today
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    JPATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    cpath = CLEAN_DIR / "artray_cameras.csv"
    with cpath.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (RAW_DIR / "import_meta.json").write_text(
        json.dumps(
            {
                "brand": "ARTRAY",
                "count": len(rows),
                "source": "artray.co.jp EN product tables",
                "scraped_at": today,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    try:
        from scrapers.brands.artray.adapter import write_xlsx  # noqa: WPS433

        write_xlsx(rows)
        print("[xlsx] openpyxl ok", flush=True)
    except Exception as e:
        print(f"[xlsx] openpyxl failed: {e}; SpreadsheetML", flush=True)
        write_spreadsheetml(rows, CLEAN_DIR / "artray_cameras.xlsx")
        try:
            write_spreadsheetml(rows, DESKTOP / "ARTRAY_面阵相机列表.xlsx")
        except OSError as de:
            write_spreadsheetml(rows, DESKTOP / "ARTRAY_面阵相机列表_新.xlsx")
            print(f"[warn] desktop: {de}", flush=True)
    print(f"[summary] n={len(rows)} cat={Counter(r.get('category') for r in rows).most_common()}", flush=True)
    print(f"[summary] iface={Counter(r.get('interface') for r in rows).most_common()}", flush=True)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--from-cache", action="store_true", help="Re-parse series_*.html")
    args = ap.parse_args()
    if args.from_cache:
        rows = reparse_from_cache()
        print(f"[done cache-parse] n={len(rows)}", flush=True)
        return
    rows = json.loads(JPATH.read_text(encoding="utf-8"))
    reemit_only(rows)
    print("[done reemit]", flush=True)


if __name__ == "__main__":
    main()
