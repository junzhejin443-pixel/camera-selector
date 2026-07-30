"""List camera brands from clean outputs."""
import json
from pathlib import Path

clean = Path(__file__).resolve().parents[1] / "storage" / "clean"

area: dict[str, tuple] = {}
for p in sorted(clean.glob("*_cameras.json")):
    if "linescan" in p.name:
        continue
    slug = p.name.replace("_cameras.json", "")
    data = json.loads(p.read_text(encoding="utf-8"))
    n = len(data) if isinstance(data, list) else 0
    bzh = ben = ""
    if data and isinstance(data[0], dict):
        bzh = data[0].get("brand") or ""
        ben = data[0].get("brand_en") or data[0].get("brand") or ""
    area[slug] = (n, bzh, ben)

line: dict[str, tuple] = {}
for p in sorted(clean.glob("*_linescan_cameras.json")):
    slug = p.name.replace("_linescan_cameras.json", "")
    data = json.loads(p.read_text(encoding="utf-8"))
    n = len(data) if isinstance(data, list) else 0
    bzh = ben = ""
    if data and isinstance(data[0], dict):
        bzh = data[0].get("brand") or ""
        ben = data[0].get("brand_en") or data[0].get("brand") or ""
    line[slug] = (n, bzh, ben)

sens: dict[str, tuple] = {}
for p in list(clean.glob("*_sensors.json")) + list(clean.glob("*_linescan_sensors.json")):
    slug = p.stem.replace("_linescan_sensors", "").replace("_sensors", "")
    data = json.loads(p.read_text(encoding="utf-8"))
    n = len(data) if isinstance(data, list) else 0
    bzh = ben = ""
    if data and isinstance(data[0], dict):
        bzh = data[0].get("brand") or ""
        ben = data[0].get("brand_en") or ""
    sens[slug] = (n, bzh, ben)

print("相机品牌（面阵/线阵）")
print(f"{'slug':16} {'中文':16} {'EN':22} {'面阵':>6} {'线阵':>6}")
print("-" * 72)
for slug in sorted(set(area) | set(line)):
    a = area.get(slug, (0, "", ""))
    l = line.get(slug, (0, "", ""))
    bzh = a[1] or l[1] or slug
    ben = a[2] or l[2] or ""
    print(f"{slug:16} {bzh:16} {str(ben)[:22]:22} {a[0]:6} {l[0]:6}")

print()
print(f"面阵品牌: {len(area)}  机型合计: {sum(v[0] for v in area.values())}")
print(f"线阵品牌: {len(line)}  机型合计: {sum(v[0] for v in line.values())}")
print(f"相机品牌去重: {len(set(area) | set(line))}")

print()
print("传感器（非整机）")
for slug, (n, bzh, ben) in sorted(sens.items()):
    print(f"  {slug:14} {bzh:12} {ben:14} n={n}")
