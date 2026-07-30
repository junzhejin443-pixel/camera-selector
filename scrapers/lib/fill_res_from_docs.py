"""
For basler cameras missing res_w/h: fetch docs once per sensor, fill all models with that sensor.
Then re-run enrich export.
"""
from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.basler.adapter import enrich_from_docs  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"
CAM_JSON = CLEAN / "basler_cameras.json"


def main() -> None:
    rows = json.loads(CAM_JSON.read_text(encoding="utf-8"))
    by_sensor: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if not r.get("res_w") and r.get("sensor"):
            by_sensor[r["sensor"]].append(r)

    print(f"sensors missing res: {len(by_sensor)}")
    filled_map: dict[str, dict] = {}

    for i, (sensor, cams) in enumerate(sorted(by_sensor.items()), 1):
        sample = dict(cams[0])  # copy
        print(f"[{i}/{len(by_sensor)}] docs {sample['model']} ({sensor})")
        sample = enrich_from_docs(sample, sleep_s=0.8)
        if sample.get("res_w"):
            filled_map[sensor] = {
                "res_w": sample.get("res_w"),
                "res_h": sample.get("res_h"),
                "res_text": sample.get("res_text"),
                "pixel_um": sample.get("pixel_um"),
                "shutter": sample.get("shutter"),
                "lens_mount": sample.get("lens_mount"),
                "optical_format": sample.get("optical_format"),
            }
            print(f"  -> {filled_map[sensor]['res_text']} pix={filled_map[sensor]['pixel_um']}")
        else:
            print(f"  -> fail status={sample.get('status')}")

    n = 0
    for r in rows:
        s = r.get("sensor")
        if r.get("res_w") or s not in filled_map:
            continue
        info = filled_map[s]
        for k, v in info.items():
            if v is not None and (r.get(k) is None or k.startswith("res")):
                if k.startswith("res") or r.get(k) is None:
                    r[k] = v
        if r.get("res_w") and r.get("res_h"):
            r["res_text"] = f"{r['res_w']}x{r['res_h']}"
            n += 1
            if r.get("status") == "list_only":
                r["status"] = "res_from_docs_via_sensor"

    CAM_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"updated cameras with res: {n}")
    print(f"still missing: {sum(1 for r in rows if not r.get('res_w'))}")


if __name__ == "__main__":
    main()
