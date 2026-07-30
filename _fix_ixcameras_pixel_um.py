"""Fill iX Cameras i-SPEED 7 series pixel_um from official specs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "ixcameras_cameras.json"
)

# i-SPEED 7 Series brochure: custom CMOS 2072x1536, 13.5 µm pixel
# Sensor active area 27.972 x 20.736 mm (matches 2072*13.5 / 1536*13.5)
FIXES: dict[str, dict] = {
    "i-SPEED 717": {
        "pixel_um": 13.5,
        "sensor": "iX Custom CMOS",
        "note": "iX i-SPEED 7 Series brochure official 13.5 um @ 2072x1536",
    },
    "i-SPEED 721": {
        "pixel_um": 13.5,
        "sensor": "iX Custom CMOS",
        "note": "iX i-SPEED 7 Series brochure official 13.5 um @ 2072x1536",
    },
    "i-SPEED 727": {
        "pixel_um": 13.5,
        "sensor": "iX Custom CMOS",
        "note": "iX i-SPEED 7 Series brochure official 13.5 um @ 2072x1536",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        if m not in FIXES:
            continue
        patch = dict(FIXES[m])
        old = r.get("pixel_um")
        note = patch.pop("note", None)
        for k, v in patch.items():
            r[k] = v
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
