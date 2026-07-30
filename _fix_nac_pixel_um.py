"""Fill NAC MEMRECAM pixel_um from official specs / peer-reviewed sources."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "nac_cameras.json"

FIXES: dict[str, dict] = {
    # ACS family: proprietary CMOS 28.16 x 19.71 mm @ 1280x896 → 22 µm
    # Confirmed: nac product pages + Optica / academic papers (22 um/pixel)
    "MEMRECAM ACS-1 M40": {
        "pixel_um": 22.0,
        "sensor": "NAC Custom CMOS",
        "note": "NAC ACS sensor 28.16x19.71 mm / 1280x896 = 22 um; peer-reviewed 22 um/pixel",
    },
    "MEMRECAM ACS-1 M60": {
        "pixel_um": 22.0,
        "sensor": "NAC Custom CMOS",
        "note": "NAC ACS sensor 28.16x19.71 mm / 1280x896 = 22 um; papers cite 22 um",
    },
    "MEMRECAM ACS-3 M16": {
        "pixel_um": 22.0,
        "sensor": "NAC Custom CMOS",
        "note": "ACS-3 same 1280x896 ACS-class sensor; 22 um pitch",
    },
    # GO-4K: catalog already tags GSPRINT4510 → official 4.5 um
    "MEMRECAM GO-4K": {
        "pixel_um": 4.5,
        "sensor": "GSPRINT4510",
        "note": "Gpixel GSPRINT4510 official 4.5 um; res 4608x2176 matches",
    },
    # HX-7s: datasheet optical format 35.20 mm @ 2560x1920 (4:3) → 11 um
    # Keio Univ. paper: 11 um x 11 um; VA RFQ: 11 micron pitch
    "MEMRECAM HX-7s": {
        "pixel_um": 11.0,
        "sensor": "NAC Custom CMOS",
        "note": "HX-7s optical format 35.20 mm @ 2560x1920 → 11 um; academic 11 um",
    },
    # GO-9/12: same 896-row height as ACS, marketed ACS-level sensitivity
    # Peer estimate: same 22 um pitch class (not on public datasheet)
    "MEMRECAM GO-12": {
        "pixel_um": 22.0,
        "sensor": "NAC Custom CMOS",
        "note": "peer: GO 1008x896 ACS-level sensitivity; same 896-row class as ACS 22 um pitch",
    },
    "MEMRECAM GO-9": {
        "pixel_um": 22.0,
        "sensor": "NAC Custom CMOS",
        "note": "peer: GO 1008x896 ACS-level sensitivity; same 896-row class as ACS 22 um pitch",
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
