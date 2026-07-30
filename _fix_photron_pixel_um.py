"""Fill Photron FASTCAM pixel_um from official Photron datasheets."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "photron_cameras.json"

FIXES: dict[str, dict] = {
    # Nova S series — 20 µm @ 1024x1024
    "FASTCAM Nova S6": {
        "pixel_um": 20.0,
        "note": "Photron Nova S family datasheet 20 um @ 1024x1024",
    },
    "FASTCAM Nova S9": {
        "pixel_um": 20.0,
        "note": "Photron Nova S family datasheet 20 um @ 1024x1024",
    },
    "FASTCAM Nova S12": {
        "pixel_um": 20.0,
        "note": "Photron Nova S family datasheet 20 um @ 1024x1024",
    },
    "FASTCAM Nova S16": {
        "pixel_um": 20.0,
        "note": "Photron Nova S family datasheet 20 um @ 1024x1024",
    },
    "FASTCAM Nova S20": {
        "pixel_um": 20.0,
        "note": "Photron Nova S20 official 20 um x 20 um",
    },
    # Nova / Mini R 4K — 6.5 µm @ 4096x2304
    "FASTCAM Nova R3-4K": {
        "pixel_um": 6.5,
        "note": "Photron Nova R3-4K official 6.5 um @ 4096x2304",
    },
    "FASTCAM Nova R5-4K": {
        "pixel_um": 6.5,
        "note": "Photron Nova R5-4K official 6.5 um @ 4096x2304",
    },
    "FASTCAM Mini R3-4K": {
        "pixel_um": 6.5,
        "note": "Photron Mini R3-4K official 6.5 um @ 4096x2304",
    },
    "FASTCAM Mini R5-4K": {
        "pixel_um": 6.5,
        "note": "Photron Mini R5-4K official 6.5 um @ 4096x2304",
    },
    # Mini W — 13 µm @ 2048x1152
    "FASTCAM Mini W2": {
        "pixel_um": 13.0,
        "note": "Photron Mini W2/W5 official 13 um @ 2048x1152",
    },
    "FASTCAM Mini W5": {
        "pixel_um": 13.0,
        "note": "Photron Mini W5 official 13 um @ 2048x1152",
    },
    # Mini CX / MH6 — 6.6 µm HD class
    "FASTCAM Mini CX": {
        "pixel_um": 6.6,
        "note": "Photron Mini CX datasheet 6.6 um square",
    },
    "FASTCAM MH6": {
        "pixel_um": 6.6,
        "note": "Photron MH6 datasheet 6.6 um square (same HD multi-head class as Mini CX)",
    },
    "FASTCAM MH6 LT": {
        "pixel_um": 6.6,
        "note": "MH6 LT same multi-head 6.6 um sensor class",
    },
    # Streaming
    "FASTCAM INFINICAM": {
        "pixel_um": 10.0,
        "note": "Photron INFINICAM distributor specs 10 um",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        if m not in FIXES:
            continue
        patch = copy.deepcopy(FIXES[m])
        old = r.get("pixel_um")
        note = patch.pop("note", None)
        for k, v in patch.items():
            r[k] = v
        if r.get("sensor") in (None, "", "定制"):
            r["sensor"] = "Photron Custom CMOS"
            r["sensor_type"] = "CMOS"
            r["chip_vendor_guess"] = "Photron"
        if note:
            prev = r.get("remark") or ""
            if "pixel_fill" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_fill: {old} -> {r.get('pixel_um')}; {note}"
                ).strip(" |")
        n += 1
        print(f"  {m}: {old} -> {r.get('pixel_um')}")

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
    still = [
        r.get("model")
        for r in rows
        if r.get("pixel_um") in (None, "")
        or (isinstance(r.get("pixel_um"), (int, float)) and float(r["pixel_um"]) <= 0)
    ]
    print(f"[done] filled={n} still_empty={still}")


if __name__ == "__main__":
    main()
