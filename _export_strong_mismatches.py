"""Export strong multi-field camera-vs-chip mismatches."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
r = json.loads((OUT / "cam_vs_chip_mismatches.json").read_text(encoding="utf-8"))
high = r["high_mismatches"]
vendorish = {
    "gpixel",
    "aptina",
    "gsense",
    "vieworks hybrid tdi",
    "teledyne e2v ccd",
    "sony",
    "cmos",
    "ccd",
}

by: dict[tuple, list] = defaultdict(list)
for m in high:
    sens = (m.get("cam_sensor") or "").strip()
    if sens.lower() in vendorish or len(sens) < 4:
        continue
    by[(m.get("brand"), m.get("model"), sens)].append(m)

strong = []
for (brand, model, sens), items in by.items():
    fields = {i["field"]: i for i in items}
    score = 0
    if "pixel_um" in fields:
        score += 2
    if "res_w" in fields:
        score += 2
    if "res_h" in fields:
        score += 1
    if score < 3:
        continue
    strong.append(
        {
            "brand": brand,
            "model": model,
            "sensor": sens,
            "cam_res": items[0].get("cam_res"),
            "chip_res": items[0].get("chip_res"),
            "cam_pixel_um": items[0].get("cam_pixel_um"),
            "chip_pixel_um": items[0].get("chip_pixel_um"),
            "fields": ",".join(sorted(fields)),
            "score": score,
            "note": "; ".join(i["note"] for i in items),
            "chip_source": items[0].get("chip_source"),
        }
    )

strong.sort(key=lambda x: (-x["score"], x["brand"] or "", x["model"] or ""))

with (OUT / "cam_vs_chip_STRONG.csv").open("w", encoding="utf-8-sig", newline="") as f:
    if strong:
        w = csv.DictWriter(f, fieldnames=list(strong[0].keys()))
        w.writeheader()
        w.writerows(strong)

lines = [
    "# 相机 vs 芯片 强差异（疑似芯片标错）",
    "",
    "规则: 同一型号上 **分辨率宽 + 像元** 同时与芯片库不符（或三字段皆不符）。",
    "排除 Gpixel/Aptina 等厂商名占位。",
    "",
    f"共 **{len(strong)}** 台相机。",
    "",
    "## 按品牌",
    "",
]
for b, c in Counter(x["brand"] for x in strong).most_common():
    lines.append(f"- {b}: {c}")
lines += ["", "## 按芯片 PN", ""]
for s, c in Counter(x["sensor"] for x in strong).most_common(30):
    lines.append(f"- `{s}`: {c}")
lines += [
    "",
    "## 明细",
    "",
    "| 品牌 | 型号 | 标注芯片 | 相机 res | 芯片库 res | 相机 μm | 芯片 μm | 不符字段 |",
    "|------|------|----------|----------|------------|---------|---------|----------|",
]
for x in strong:
    lines.append(
        f"| {x['brand']} | {x['model']} | {x['sensor']} | {x['cam_res']} | "
        f"{x['chip_res']} | {x['cam_pixel_um']} | {x['chip_pixel_um']} | {x['fields']} |"
    )

(OUT / "cam_vs_chip_STRONG.md").write_text("\n".join(lines), encoding="utf-8")
print("strong", len(strong))
print("by brand", Counter(x["brand"] for x in strong).most_common(15))
print("by sensor", Counter(x["sensor"] for x in strong).most_common(15))
for x in strong[:25]:
    print(
        x["brand"],
        x["model"],
        x["sensor"],
        f"cam {x['cam_res']}@{x['cam_pixel_um']}",
        f"chip {x['chip_res']}@{x['chip_pixel_um']}",
    )
