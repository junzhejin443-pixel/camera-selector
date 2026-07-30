"""
Enrich basler_cameras.json:
  - color/Mono from model name
  - res_w/res_h/pixel_um from sensor_library (when available)
  - re-export csv + xlsx

Usage:
  python -m scrapers.lib.enrich_basler_list
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.basler_model import parse_basler_color  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"
CAM_JSON = CLEAN / "basler_cameras.json"
SENSOR_JSON = CLEAN / "sensor_library.json"


def load_sensor_index() -> dict[str, dict[str, Any]]:
    if not SENSOR_JSON.exists():
        print("[warn] sensor_library.json missing — resolution fill limited")
        return {}
    rows = json.loads(SENSOR_JSON.read_text(encoding="utf-8"))
    idx: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("sensor") or "").upper().replace(" ", "")
        if key:
            idx[key] = r
    return idx


def enrich(rows: list[dict[str, Any]], sensors: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    color_filled = 0
    res_filled = 0
    pix_filled = 0
    color_fail = 0

    for r in rows:
        # --- color from model ---
        parsed = parse_basler_color(r.get("model"))
        if parsed:
            if r.get("color") != parsed:
                color_filled += 1
            r["color"] = parsed
            # Chinese display helper field for Excel
            r["color_zh"] = "黑白" if parsed == "Mono" else "彩色"
        else:
            color_fail += 1
            if not r.get("color"):
                r["color_zh"] = None
            else:
                r["color_zh"] = (
                    "黑白"
                    if r["color"] == "Mono"
                    else ("彩色" if r["color"] == "Color" else r["color"])
                )

        # --- resolution / pixel from sensor library ---
        skey = (r.get("sensor") or "").upper().replace(" ", "")
        s = sensors.get(skey) if skey else None
        if s:
            if not r.get("res_w") and s.get("res_w"):
                r["res_w"] = s["res_w"]
                r["res_h"] = s.get("res_h")
                r["res_text"] = s.get("res_text") or (
                    f"{s['res_w']}x{s['res_h']}" if s.get("res_h") else None
                )
                res_filled += 1
            elif r.get("res_w") is None and s.get("res_text"):
                # try text only
                r["res_text"] = s["res_text"]

            if r.get("pixel_um") is None and s.get("pixel_um") is not None:
                r["pixel_um"] = s["pixel_um"]
                pix_filled += 1

            # optical if missing or corrupt
            if (not r.get("optical_format") or str(r.get("optical_format")).startswith("DATE")) and s.get(
                "optical_format"
            ):
                if not str(s.get("optical_format", "")).startswith("DATE"):
                    r["optical_format"] = s["optical_format"]

            if not r.get("shutter") and s.get("shutter"):
                r["shutter"] = s["shutter"]

        # keep res_text in sync
        if r.get("res_w") and r.get("res_h") and not r.get("res_text"):
            r["res_text"] = f"{r['res_w']}x{r['res_h']}"

    print(f"[color] set/updated from model: {color_filled}, unresolved: {color_fail}")
    print(f"[res] filled from sensor_library: {res_filled}")
    print(f"[pixel] filled from sensor_library: {pix_filled}")
    print(
        f"[stats] color={Counter(r.get('color') for r in rows)} "
        f"with_res={sum(1 for r in rows if r.get('res_w'))}/{len(rows)}"
    )
    if color_fail:
        fails = [r["model"] for r in rows if not parse_basler_color(r.get("model"))][:15]
        print("[color] unresolved samples:", fails)
    return rows


def write_json_csv(rows: list[dict[str, Any]]) -> None:
    CAM_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    csv_path = CLEAN / "basler_cameras.csv"
    fields = list(rows[0].keys()) if rows else []
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"[out] {CAM_JSON}")
    print(f"[out] {csv_path}")


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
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
        ("sku", "订货号SKU"),
        ("url", "产品页"),
        ("docs_url", "文档页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Basler面阵"
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E79")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    for c, (_, label) in enumerate(cols, 1):
        cell = ws.cell(1, c, label)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for r_i, row in enumerate(rows, 2):
        for c, (key, _) in enumerate(cols, 1):
            cell = ws.cell(r_i, c, row.get(key))
            cell.border = thin
            cell.alignment = Alignment(vertical="center")

    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    widths = {
        "型号": 24,
        "品牌": 10,
        "系列": 10,
        "传感器": 14,
        "分辨率宽": 10,
        "分辨率高": 10,
        "分辨率": 14,
        "像元_um": 10,
        "光学尺寸": 12,
        "曝光模式": 10,
        "颜色": 10,
        "彩色黑白": 10,
        "像素数_MP": 10,
        "帧率_fps": 10,
        "接口": 12,
        "镜头接口": 10,
        "订货号SKU": 12,
        "产品页": 42,
        "文档页": 36,
        "数据状态": 14,
        "来源": 36,
        "抓取日期": 12,
        "备注": 36,
    }
    for c, (_, label) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(c)].width = widths.get(label, 12)

    # summary
    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Basler 面阵相机列表（已补：彩色黑白/部分分辨率）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有分辨率宽高: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = "彩色黑白分布"
    ws2["A6"].font = Font(bold=True)
    for i, (k, v) in enumerate(Counter(r.get("color_zh") or r.get("color") for r in rows).most_common(), 7):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN / "basler_cameras.xlsx"
    desktop = Path(r"C:\Users\22082\Desktop")
    out2 = desktop / "Basler_面阵相机列表.xlsx"
    out3 = desktop / "Basler_面阵相机列表_已补全.xlsx"
    wb.save(out1)
    print(f"[out] {out1}")
    for path in (out2, out3):
        try:
            wb.save(path)
            print(f"[out] {path}")
            break
        except PermissionError:
            print(f"[warn] file locked, try next: {path}")
    else:
        print("[warn] Desktop xlsx not saved (close Excel and re-run)")


def main() -> None:
    rows = json.loads(CAM_JSON.read_text(encoding="utf-8"))
    sensors = load_sensor_index()
    rows = enrich(rows, sensors)
    write_json_csv(rows)
    write_xlsx(rows)


if __name__ == "__main__":
    main()
