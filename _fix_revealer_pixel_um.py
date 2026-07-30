"""Fill 千眼狼 (Revealer) pixel_um from Gpixel official + peer for S-series."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "revealer_cameras.json"

# Official Gpixel datasheets + peer for unlisted S-series chip
SENSOR_PIXEL: dict[str, dict] = {
    "GSPRINT4521": {
        "pixel_um": 4.5,
        "note": "Gpixel GSPRINT4521 official 4.5 um x 4.5 um (APS-C high-speed)",
    },
    "GSPRINT4510": {
        "pixel_um": 4.5,
        "note": "Gpixel GSPRINT4510 official 4.5 um x 4.5 um (4/3 high-speed)",
    },
    "GSPRINT2001BSI": {
        "pixel_um": 20.0,
        "note": "Gpixel GSPRINT2001BSI official 20 um x 20 um BSI",
    },
    # No public Gpixel "GSPRINT4501" page; S13xx is 1280x1024 class.
    # Peer: 深视 SH3 @ 1280x1024 product pages list 14.6 um.
    "GSPRINT4501": {
        "pixel_um": 14.6,
        "note": "peer: 深视 SH3 1280x1024 class 14.6 um (no public GSPRINT4501 datasheet; PN may be internal)",
    },
}

# Correct known wrong values already in clean (e.g. GR* listed 9.0 = 2x2 effective)
FORCE_CORRECT: dict[str, float] = {
    "GSPRINT4510": 4.5,  # official native pitch, not binned 9.0
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    filled = 0
    forced = 0
    for r in rows:
        sens = (r.get("sensor") or "").strip().upper()
        if sens not in SENSOR_PIXEL and sens not in FORCE_CORRECT:
            continue
        old = r.get("pixel_um")
        empty = old in (None, "") or (
            isinstance(old, (int, float)) and float(old) <= 0
        )
        official = SENSOR_PIXEL.get(sens, {}).get("pixel_um") or FORCE_CORRECT.get(
            sens
        )
        note = SENSOR_PIXEL.get(sens, {}).get("note", f"{sens} official")

        if empty:
            r["pixel_um"] = official
            prev = r.get("remark") or ""
            if "pixel_fill" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_fill: {old} -> {official}; {note}"
                ).strip(" |")
            filled += 1
            print(f"  fill {r.get('model')}: {old} -> {official} ({sens})")
            continue

        # force-correct wrong non-empty (GR* 9.0 on GSPRINT4510)
        if sens in FORCE_CORRECT:
            try:
                cur = float(old)
            except (TypeError, ValueError):
                continue
            target = FORCE_CORRECT[sens]
            if abs(cur - target) > 0.05:
                r["pixel_um"] = target
                prev = r.get("remark") or ""
                if "pixel_fill" not in prev:
                    r["remark"] = (
                        f"{prev} | pixel_fill: {old} -> {target}; correct to native "
                        f"Gpixel pitch (was likely 2x2 effective); {note}"
                    ).strip(" |")
                forced += 1
                print(f"  fix  {r.get('model')}: {old} -> {target} ({sens})")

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
    print(f"[done] filled={filled} forced={forced} still_empty={still}")


if __name__ == "__main__":
    main()
