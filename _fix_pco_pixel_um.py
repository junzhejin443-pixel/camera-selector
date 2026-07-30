"""Fill PCO pixel_um from official Excelitas/PCO datasheets."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "pco_cameras.json"

# Official: dicam series sCMOS readout = 6.5 µm (C1/C4/C8, LT/LX/UHS/standard)
# Official: dimax 3.6 DS ST CLHS = 11 µm (same family as dimax 3.6 ST)
FIXES: dict[str, dict] = {
    # dicam C1 family
    "pco.dicam C1 Single-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "Excelitas pco.dicam C1 datasheet: 2048x2048 sCMOS 6.5 um",
    },
    "pco.dicam C1 LX Single-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C1 LX same 2048x2048 sCMOS 6.5 um class",
    },
    "pco.dicam C1 LT Single-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "Excelitas pco.dicam C1 LT datasheet: 1504x1504 6.5 um sCMOS",
    },
    "pco.dicam C1 UHS Single-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "Excelitas pco.dicam C1 UHS datasheet: 1504x1504 6.5 um x 6.5 um",
    },
    # dicam C4 family
    "pco.dicam C4 Four-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C4 multi-channel same sCMOS 6.5 um @ 2048x2048",
    },
    "pco.dicam C4 LX Four-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C4 LX same 2048x2048 sCMOS 6.5 um",
    },
    "pco.dicam C4 LT Four-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C4 LT same 1504x1504 sCMOS 6.5 um (UHS/LT class)",
    },
    "pco.dicam C4 UHS Four-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C1/C4/C8 UHS datasheet frame table; 1504x1504 6.5 um",
    },
    # dicam C8 family
    "pco.dicam C8 Eight-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C8 datasheet: 2048x2048 6.5 um sCMOS",
    },
    "pco.dicam C8 LX Eight-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C8 LX same 2048x2048 sCMOS 6.5 um",
    },
    "pco.dicam C8 LT Eight-channel intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C8 LT same 1504x1504 sCMOS 6.5 um",
    },
    "pco.dicam C8 UHS Eight-Channel Intensified": {
        "pixel_um": 6.5,
        "note": "pco.dicam C1/C4/C8 UHS datasheet; 1504x1504 6.5 um",
    },
    # dimax high-speed
    "pco.dimax 3.6 DS ST CLHS": {
        "pixel_um": 11.0,
        "note": "Excelitas pco.dimax 3.6 DS ST CLHS official 11 um (same as dimax 3.6 ST)",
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
