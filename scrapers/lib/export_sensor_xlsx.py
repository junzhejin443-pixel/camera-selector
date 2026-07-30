"""Export sensor_library.json to Excel."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "storage" / "clean"


def main() -> None:
    rows = json.loads((CLEAN / "sensor_library.json").read_text(encoding="utf-8"))
    print("total", len(rows))
    print("status", Counter(r.get("status") for r in rows))
    print("with cameras", sum(1 for r in rows if (r.get("camera_count") or 0) > 0))
    brands: Counter[str] = Counter()
    for r in rows:
        for b in (r.get("camera_brands") or "").split(";"):
            b = b.strip()
            if b:
                brands[b] += 1
    print("brands on chips:", dict(brands))

    cols = [
        ("sensor", "传感器"),
        ("chip_vendor", "芯片厂"),
        ("chip_vendor_guess", "厂商猜测"),
        ("res_w", "分辨率宽"),
        ("res_h", "分辨率高"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("mp", "像素_MP"),
        ("camera_count", "关联相机数"),
        ("camera_brands", "关联品牌"),
        ("camera_models", "关联机型"),
        ("source", "来源"),
        ("status", "状态"),
        ("sheet", "Excel表"),
        ("scraped_at", "更新日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "芯片库"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="2F5496")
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
    ordered = sorted(
        rows, key=lambda x: (x.get("chip_vendor") or "", x.get("sensor") or "")
    )
    for ri, r in enumerate(ordered, 2):
        for c, (k, _) in enumerate(cols, 1):
            cell = ws.cell(ri, c, r.get(k))
            cell.border = thin
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["M"].width = 18
    ws.column_dimensions["N"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "工业相机芯片库（Sensor.xlsx + Basler + 海康）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"芯片总数: {len(rows)}"
    ws2["A3"] = (
        f"有关联相机: {sum(1 for r in rows if (r.get('camera_count') or 0) > 0)}"
    )
    ws2["A4"] = f"仅xlsx: {sum(1 for r in rows if r.get('status') == 'from_xlsx')}"
    ws2["A5"] = (
        f"xlsx+相机: {sum(1 for r in rows if r.get('status') == 'xlsx+cameras')}"
    )
    ws2["A6"] = (
        f"仅相机反推: {sum(1 for r in rows if r.get('status') == 'cameras_only')}"
    )
    ws2["A8"] = "厂商分布"
    for i, (k, v) in enumerate(
        Counter(r.get("chip_vendor") for r in rows).most_common(), 9
    ):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    start = 9 + len(Counter(r.get("chip_vendor") for r in rows)) + 2
    ws2[f"A{start}"] = "关联品牌（出现在多少颗芯上）"
    for i, (k, v) in enumerate(brands.most_common(), start + 1):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN / "sensor_library.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "芯片库_sensor_library.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print("saved", out2)
    except PermissionError:
        out3 = Path(r"C:\Users\22082\Desktop") / "芯片库_sensor_library_新.xlsx"
        wb.save(out3)
        print("saved", out3)
    print("saved", out1)
    print("top by camera_count:")
    for r in sorted(rows, key=lambda x: -(x.get("camera_count") or 0))[:10]:
        print(
            f"  {r['sensor']:16} n={r.get('camera_count'):3} "
            f"brands={r.get('camera_brands')} status={r.get('status')}"
        )


if __name__ == "__main__":
    main()
