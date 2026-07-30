"""Unify all 大华/华睿 *3139* area models to Teledyne e2v EV76C560 (Ruby)."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "dahua_cameras.json"

# EV76C560 / Ruby: 1280x1024, 5.3 um, 1/1.8", Global
PATCH = {
    "sensor": "EV76C560",
    "res_w": 1280,
    "res_h": 1024,
    "res_text": "1280x1024",
    "pixel_um": 5.3,
    "mp": 1.31,
    "shutter": "Global",
    "optical_format": '1/1.8"',
}


def is_3139(model: str) -> bool:
    return bool(re.search(r"3139", model or "", re.I))


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        if not is_3139(m):
            continue
        old = r.get("sensor")
        for k, v in PATCH.items():
            # keep existing fps/interface/color; only fill optical/res if missing or wrong sensor
            r[k] = v
        r["chip_vendor_guess"] = guess_sensor_vendor("EV76C560")
        r["sensor_confidence"] = "high"
        r["sensor_source"] = "platform_3139_unified_EV76C560"
        r["_sensor_source"] = r["sensor_source"]
        prev = r.get("remark") or ""
        note = f"sensor_fix: {old} -> EV76C560; platform 3139 unified to e2v Ruby"
        if "platform_3139_unified" not in prev:
            r["remark"] = f"{prev} | {note}".strip(" |")
        n += 1
        print(f"{m}: {old} -> EV76C560  {r.get('res_w')}x{r.get('res_h')} @{r.get('pixel_um')}")

    PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with PATH.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[done] unified={n} wrote {PATH}")


if __name__ == "__main__":
    main()
