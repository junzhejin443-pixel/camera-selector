import json
from collections import Counter
rows=json.load(open("scrapers/storage/clean/sensor_library.json",encoding="utf-8"))
print("total", len(rows))
print("status", Counter(r["status"] for r in rows))
print("--- top by camera_count ---")
for r in sorted(rows, key=lambda x: -(x.get("camera_count") or 0))[:8]:
    print(r["sensor"], r["chip_vendor"], r["camera_count"], r.get("res_text"), r.get("pixel_um"), r.get("optical_format"))
print("--- DATE_CORRUPT ---")
for r in rows:
    if str(r.get("optical_format","")).startswith("DATE"):
        print(r["sensor"], r["optical_format"], r["sheet"])
print("--- cameras_only ---", sum(1 for r in rows if r["status"]=="cameras_only"))
for r in [x for x in rows if x["status"]=="cameras_only"][:10]:
    print(r["sensor"], r["camera_count"])
