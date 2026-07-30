import csv
import json
from pathlib import Path

p = Path("scrapers/storage/clean/bluevision_linescan_cameras.json")
rows = json.loads(p.read_text(encoding="utf-8"))
for r in rows:
    m = str(r.get("model") or "")
    if not (m.startswith("BV-C3103") or m.startswith("BV-C3105")):
        continue
    old = r.get("sensor")
    r["sensor"] = "InGaAs"
    r["sensor_manufacturer"] = "Unknown"
    r["chip_vendor_guess"] = "Unknown"
    r["sensor_confidence"] = "high"
    r["sensor_source"] = (
        "BlueVision official: 0.5K InGaAs SWIR line 512x1 25um 900-1700nm"
    )
    r["sensor_type"] = "SWIR"
    prev = r.get("remark") or ""
    tag = f"sensor_fill: {old!r} -> InGaAs; official InGaAs SWIR line"
    if "sensor_fill" not in prev:
        r["remark"] = f"{prev} | {tag}".strip(" |")
    print("fixed", m, old)

p.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
fields: list[str] = []
for r in rows:
    for k in r:
        if k not in fields:
            fields.append(k)
with p.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
print("ok")
