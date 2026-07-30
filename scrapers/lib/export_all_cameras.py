"""Export master list of all scraped brand cameras."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

CLEAN = Path(__file__).resolve().parents[1] / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")


def main() -> None:
    files = sorted(CLEAN.glob("*_cameras.json"))
    rows_all: list[dict] = []
    brand_stats: list[tuple[str, str, int]] = []

    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print("fail", f.name, e)
            continue
        if not isinstance(data, list):
            continue
        brand_key = f.name.replace("_cameras.json", "")
        brands = Counter((r.get("brand") or brand_key) for r in data)
        brand_label = max(brands, key=brands.get) if brands else brand_key
        brand_stats.append((str(brand_label), brand_key, len(data)))
        for r in data:
            res = r.get("res_text")
            if not res and r.get("res_w") and r.get("res_h"):
                res = f"{r.get('res_w')}x{r.get('res_h')}"
            rows_all.append(
                {
                    "brand_key": brand_key,
                    "brand": r.get("brand") or brand_label,
                    "model": r.get("model") or r.get("product_name") or "",
                    "series": r.get("series") or "",
                    "sensor": r.get("sensor") or "",
                    "res": res or "",
                    "mp": r.get("mp"),
                    "fps": r.get("fps"),
                    "interface": r.get("interface") or "",
                    "color": r.get("color") or r.get("color_zh") or "",
                    "pixel_um": r.get("pixel_um"),
                    "url": r.get("url") or "",
                }
            )

    brand_stats.sort(key=lambda x: -x[2])
    rows_all.sort(key=lambda r: (str(r["brand"]), str(r["model"])))

    print("=== BRAND SUMMARY ===")
    print(f"brands={len(brand_stats)} total_models={len(rows_all)}")
    for label, key, n in brand_stats:
        print(f"{n:5d}  {label}  ({key})")

    # CSV
    master_csv = CLEAN / "ALL_cameras_list.csv"
    fields = [
        "brand",
        "brand_key",
        "model",
        "series",
        "sensor",
        "res",
        "mp",
        "fps",
        "interface",
        "color",
        "pixel_um",
        "url",
    ]
    with master_csv.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows_all)
    print("wrote", master_csv)

    # XLSX
    wb = Workbook()
    ws = wb.active
    ws.title = "全部相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    headers = [
        "品牌",
        "型号",
        "系列",
        "传感器",
        "分辨率",
        "MP",
        "帧率",
        "接口",
        "颜色",
        "像元um",
        "产品页",
    ]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(1, c, h)
        cell.font = hf
        cell.fill = fill
    for ri, r in enumerate(rows_all, 2):
        ws.cell(ri, 1, r["brand"])
        ws.cell(ri, 2, r["model"])
        ws.cell(ri, 3, r["series"])
        ws.cell(ri, 4, r["sensor"])
        ws.cell(ri, 5, r["res"])
        ws.cell(ri, 6, r["mp"])
        ws.cell(ri, 7, r["fps"])
        ws.cell(ri, 8, r["interface"])
        ws.cell(ri, 9, r["color"])
        ws.cell(ri, 10, r["pixel_um"])
        ws.cell(ri, 11, r["url"])
    if rows_all:
        ws.auto_filter.ref = f"A1:K{len(rows_all) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, 12):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["K"].width = 40

    ws2 = wb.create_sheet("品牌汇总")
    for c, h in enumerate(["品牌", "机型数", "内部key"], 1):
        cell = ws2.cell(1, c, h)
        cell.font = hf
        cell.fill = fill
    for i, (label, key, n) in enumerate(brand_stats, 2):
        ws2.cell(i, 1, label)
        ws2.cell(i, 2, n)
        ws2.cell(i, 3, key)
    total_row = len(brand_stats) + 3
    ws2.cell(total_row, 1, "合计")
    ws2.cell(total_row, 2, len(rows_all))
    ws2.column_dimensions["A"].width = 22
    ws2.column_dimensions["C"].width = 16

    out1 = CLEAN / "ALL_cameras_list.xlsx"
    out2 = DESKTOP / "全部工业相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print("wrote", out2)
    except Exception as e:
        alt = DESKTOP / "全部工业相机列表_新.xlsx"
        wb.save(alt)
        print("wrote", alt, e)
    print("wrote", out1)


if __name__ == "__main__":
    main()
