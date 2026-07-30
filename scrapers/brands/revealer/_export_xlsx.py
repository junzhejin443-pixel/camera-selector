"""Export revealer_cameras.json to xlsx (clean + Desktop). Run if adapter shell fails."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
CLEAN = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")
JSON_PATH = CLEAN / "revealer_cameras.json"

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
    ("fps_text", "帧率原文"),
    ("max_fps", "峰值帧率"),
    ("interface", "接口"),
    ("shutter", "快门"),
    ("color", "颜色"),
    ("lens_mount", "镜头接口"),
    ("qe", "量子效率"),
    ("read_noise", "读出噪声"),
    ("dark_current", "暗电流"),
    ("sensor_raw", "传感器原文"),
    ("url", "产品页"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


def main() -> None:
    rows = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    wb = Workbook()
    ws = wb.active
    ws.title = "千眼狼相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for col, (_, title) in enumerate(COLS, 1):
        cell = ws.cell(1, col, title)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
    for ri, row in enumerate(rows, 2):
        for ci, (key, _) in enumerate(COLS, 1):
            cell = ws.cell(ri, ci, row.get(key))
            cell.border = thin
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    for col in range(1, len(COLS) + 1):
        letter = get_column_letter(col)
        maxlen = max(
            (len(str(ws.cell(r, col).value or "")) for r in range(1, len(rows) + 2)),
            default=8,
        )
        ws.column_dimensions[letter].width = min(max(maxlen + 2, 8), 48)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}{len(rows) + 1}"
    ws.freeze_panes = "A2"

    out1 = CLEAN / "revealer_cameras.xlsx"
    wb.save(out1)
    print(f"[out] {out1}")
    out2 = DESKTOP / "千眼狼_相机列表.xlsx"
    wb.save(out2)
    print(f"[out] {out2}")
    print(f"[done] {len(rows)} cameras")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"FAIL: {e}", file=sys.stderr)
        sys.exit(1)
