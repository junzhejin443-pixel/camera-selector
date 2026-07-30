"""Fill AOS Technologies high-speed camera pixel_um from AOS datasheets / distributor PDFs."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "aos_cameras.json"

FIXES: dict[str, dict] = {
    # L-VIT — official 10 µm Full HD
    "L-VIT 1000": {
        "pixel_um": 10.0,
        "note": "AOS L-VIT 1000 datasheet 10 micron",
    },
    "L-VIT 2500": {
        "pixel_um": 10.0,
        "note": "AOS L-VIT 2500 datasheet 10 microns / 4/3\"",
    },
    "L-VIT Platinum": {
        "pixel_um": 10.0,
        "note": "AOS L-VIT Platinum official 10.00 um",
    },
    # M-VIT / M-PRI — 14 µm @ ~1MP
    "M-VIT 4000": {
        "pixel_um": 14.0,
        "note": "AOS M-VIT 4000 datasheet 14 micron",
    },
    "M-VIT Platinum": {
        "pixel_um": 14.0,
        "note": "M-VIT Platinum same 1280x864 / 14 um class as M-VIT 4000",
    },
    "M-PRI": {
        "pixel_um": 14.0,
        "note": "AOS M-PRI official 14 micron @ 1280x800 class",
    },
    # N-series crash
    "N-EM": {
        "pixel_um": 6.6,
        "note": "AOS N-EM Platinum 6.6 micron",
    },
    "N-VIT": {
        "pixel_um": 6.6,
        "note": "N-VIT EM-family Full HD crash camera peer 6.6 um",
    },
    # S-EM / Q-EM rugged
    "S-EM": {
        "pixel_um": 14.0,
        "note": "AOS S-EM official 14 um",
    },
    "Q-EM": {
        "pixel_um": 6.6,
        "note": "Q-EM EM-series peer N-EM 6.6 um (3MP high-G)",
    },
    # PROMON streaming
    "PROMON 2000 HSR": {
        "pixel_um": 10.0,
        "note": "AOS PROMON 2000 HSR official 10.00 um / 4/3\"",
    },
    "PROMON U1000": {
        "pixel_um": 4.8,
        "note": "AOS PROMON U1000 official 4.8 um / 2/3\"",
    },
    "PROMON U750": {
        "pixel_um": 4.8,
        "note": "AOS PROMON U750 official 4.8 um / 1/2\"",
    },
    "PROMON U800": {
        "pixel_um": 4.8,
        "note": "PROMON U800 same USB3 streamer family 4.8 um",
    },
    "PROMON SCOPE G4": {
        "pixel_um": 4.8,
        "note": "SCOPE G4 uses U800/U1000 heads 4.8 um",
    },
    "PROMON Streamer": {
        "pixel_um": 4.8,
        "note": "PROMON Streamer 1280x1024 streamer class 4.8 um",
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
            r["sensor"] = "AOS Custom CMOS"
            r["sensor_type"] = "CMOS"
            r["chip_vendor_guess"] = "AOS"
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
