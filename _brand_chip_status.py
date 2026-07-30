"""Per-brand chip quality snapshot for ALL_cameras_list."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

CLEAN = Path("scrapers/storage/clean")
cams = json.loads((CLEAN / "ALL_cameras_list.json").read_text(encoding="utf-8"))
strong_path = CLEAN / "cam_vs_chip_STRONG.csv"
rep = json.loads((CLEAN / "cam_vs_chip_mismatches.json").read_text(encoding="utf-8"))

# brand totals
by_brand: dict[str, list] = defaultdict(list)
for c in cams:
    b = c.get("brand") or c.get("brand_key") or "?"
    by_brand[b].append(c)

invalid_re = re.compile(
    r"^(Teledyne\s*DALSA|DALSA|Basler|Unknown|定制|Sony\s*ICX|ICX|Custom|Gpixel)$",
    re.I,
)

rows = []
for brand, items in by_brand.items():
    n = len(items)
    no_s = sum(1 for c in items if not (c.get("sensor") or "").strip())
    inv = sum(1 for c in items if invalid_re.match((c.get("sensor") or "").strip()))
    dalsa = sum(1 for c in items if "DALSA" in (c.get("sensor") or "").upper())
    rows.append(
        {
            "brand": brand,
            "total": n,
            "no_sensor": no_s,
            "invalid_pn": inv,
            "dalsa_label": dalsa,
            "sensor_pct": round(100 * (n - no_s) / n, 1) if n else 0,
        }
    )

# strong mismatches by brand
strong_brands = Counter()
for m in rep.get("high_mismatches", []):
    pass
# use STRONG export logic roughly: multi-field from report summary
high_by = Counter(m.get("brand") for m in rep.get("high_mismatches", []))
# count unique models high
high_models = Counter()
for m in rep.get("high_mismatches", []):
    high_models[(m.get("brand"), m.get("model"))] += 1
high_cam_by_brand = Counter(k[0] for k in high_models)

# strong file
strong_by = Counter()
if strong_path.exists():
    import csv

    with strong_path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            strong_by[r.get("brand") or "?"] += 1

print("=== 全库芯片问题 TOP 品牌 ===\n")
print(f"{'品牌':16s} {'机型':>5} {'无sensor':>8} {'非法PN':>7} {'DALSA占位':>9} {'强差异':>6} {'高严条目':>8}")
print("-" * 72)

# merge brands of interest
all_b = set(by_brand) | set(strong_by) | set(high_cam_by_brand)
score = []
for b in all_b:
    items = by_brand.get(b, [])
    n = len(items)
    no_s = sum(1 for c in items if not (c.get("sensor") or "").strip())
    inv = sum(1 for c in items if invalid_re.match((c.get("sensor") or "").strip()))
    dalsa = sum(1 for c in items if (c.get("sensor") or "").strip() == "Teledyne DALSA")
    st = strong_by.get(b, 0)
    hi = high_cam_by_brand.get(b, 0)
    # priority score
    sc = st * 10 + inv * 3 + dalsa * 2 + no_s
    score.append((sc, b, n, no_s, inv, dalsa, st, hi))

score.sort(reverse=True)
for sc, b, n, no_s, inv, dalsa, st, hi in score[:35]:
    if sc == 0 and st == 0 and inv == 0:
        continue
    print(f"{b:16s} {n:5d} {no_s:8d} {inv:7d} {dalsa:9d} {st:6d} {hi:8d}")

print("\n=== 非法/占位 sensor 分布 ===")
inv_c = Counter()
for c in cams:
    s = (c.get("sensor") or "").strip()
    if invalid_re.match(s) or s in {"Teledyne DALSA", "Sony ICX", "定制", "Gpixel", "Aptina"}:
        inv_c[(c.get("brand") or "?", s)] += 1
for (b, s), n in inv_c.most_common(40):
    print(f"  {n:4d}  {b:16s}  {s}")

print("\n=== 强差异 TOP 品牌明细路径 ===")
print("  scrapers/storage/clean/cam_vs_chip_STRONG.md")
print(f"  强差异合计: {sum(strong_by.values())} 台")
print(f"  高严重度条目: {len(rep.get('high_mismatches', []))}")
print(f"  非法PN合计: {sum(1 for c in cams if invalid_re.match((c.get('sensor') or '').strip()))}")
print(f"  Teledyne DALSA 占位: {sum(1 for c in cams if (c.get('sensor') or '')=='Teledyne DALSA')}")
print(f"  无 sensor: {sum(1 for c in cams if not (c.get('sensor') or '').strip())}")
print(f"  芯片库无PN引用: {rep['summary'].get('chip_not_in_library')}")
