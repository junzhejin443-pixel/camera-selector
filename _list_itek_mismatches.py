import json
from collections import defaultdict
from pathlib import Path

r = json.loads(Path("scrapers/storage/clean/cam_vs_chip_mismatches.json").read_text(encoding="utf-8"))
cams = {c["model"]: c for c in json.loads(Path("scrapers/storage/clean/itek_cameras.json").read_text(encoding="utf-8"))}
high = [m for m in r["high_mismatches"] if m.get("brand") == "埃科"]
by = defaultdict(list)
for m in high:
    by[m["model"]].append(m)
print("models", len(by), "issues", len(high))
for model, items in sorted(by.items()):
    c = cams.get(model, {})
    i0 = items[0]
    print(
        model,
        "|",
        i0.get("cam_sensor"),
        "|",
        c.get("res_w"),
        "x",
        c.get("res_h"),
        "@",
        c.get("pixel_um"),
        "|",
        c.get("shutter"),
        "|",
        ",".join(x["field"] for x in items),
    )
