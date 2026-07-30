"""Fill Princeton Instruments pixel_um from Teledyne official product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "princeton_cameras.json"
)

FIXES: dict[str, dict] = {
    # NIRvana InGaAs — family 20 µm
    "NIRvana HS NIRvana HS": {
        "pixel_um": 20.0,
        "res_w": 640,
        "res_h": 512,
        "res_text": "640x512",
        "sensor": "InGaAs FPA",
        "note": "Teledyne NIRvana HS official: 640x512, pixel size 20 um",
    },
    "NRL-640": {
        "pixel_um": 20.0,
        "res_w": 640,
        "res_h": 512,
        "res_text": "640x512",
        "sensor": "InGaAs FPA",
        "note": "Teledyne NIRvana LN (NRL-640) family 20 um InGaAs",
    },
    "NRV-640": {
        "pixel_um": 20.0,
        "res_w": 640,
        "res_h": 512,
        "res_text": "640x512",
        "sensor": "InGaAs FPA",
        "note": "Teledyne NIRvana 640 official 20 um x 20 um",
    },
    # PI-MTE3 soft X-ray CCD — 15 µm
    "MTE3-2048B-152": {
        "pixel_um": 15.0,
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "note": "Teledyne PI-MTE3 2048B official 15 um pixel",
    },
    "MTE3-4096B-154": {
        "pixel_um": 15.0,
        "res_w": 4096,
        "res_h": 4096,
        "res_text": "4096x4096",
        "note": "Teledyne PI-MTE3 4096B official 15 um pixel",
    },
    "MTE3-4096B-154A": {
        "pixel_um": 15.0,
        "res_w": 4096,
        "res_h": 4096,
        "res_text": "4096x4096",
        "note": "Teledyne PI-MTE3 4096B 154A same 15 um sensor class",
    },
    # SCION SWIR — 10 µm (VIS-GaAs and MCT)
    "SCION-MCT-640": {
        "pixel_um": 10.0,
        "note": "Teledyne SCION MCT 640 official 10 um pitch @ 640x512",
    },
    "SCION-VISGAS-1280": {
        "pixel_um": 10.0,
        "sensor": "VIS-GaAs",
        "note": "Teledyne SCION 1280 VIS-SWIR official 10 um @ 1280x1024",
    },
    "SCION-VISGAS-640": {
        "pixel_um": 10.0,
        "sensor": "VIS-GaAs",
        "note": "Teledyne SCION 640 VIS-SWIR official 10 um @ 640x512",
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
            if k in ("res_w", "res_h", "res_text") and r.get(k) not in (None, ""):
                continue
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
