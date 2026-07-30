"""Re-verify AOS N-VIT / Q-EM / PROMON Streamer / SCOPE from official AOS docs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "aos_cameras.json"

FIXES = {
    "N-VIT": {
        "pixel_um": 6.6,
        "res_w": 1920,
        "res_h": 1080,
        "res_text": "1920x1080",
        "sensor": "AOS Custom CMOS",
        "sensor_type": "CMOS",
        "chip_vendor_guess": "AOS",
        "note": "AOS official N-VIT product page: Pixel size 6.60 um; full res 1920x1080 (1 inch)",
    },
    "Q-EM": {
        "pixel_um": 8.0,
        "res_w": 1696,
        "res_h": 1710,
        "res_text": "1696x1710",
        "sensor": "AOS Custom CMOS",
        "sensor_type": "CMOS",
        "chip_vendor_guess": "AOS",
        "note": "AOS Q-EM techspecs PDF: Pixel size 8 um @ 1696x1710",
    },
    "PROMON Streamer": {
        "pixel_um": 4.8,
        "sensor": "AOS Custom CMOS",
        "sensor_type": "CMOS",
        "chip_vendor_guess": "AOS",
        "note": "AOS PROMON Streamer G1/G2 leaflets: 4.8 um (USB streamer CMOS)",
    },
    "PROMON SCOPE G4": {
        "pixel_um": 4.8,
        "sensor": "AOS Custom CMOS",
        "sensor_type": "CMOS",
        "chip_vendor_guess": "AOS",
        "note": "AOS/chromos PROMON SCOPE G4: 4.8 um / 1/2 inch head",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    for r in rows:
        m = r.get("model") or ""
        if m not in FIXES:
            continue
        patch = dict(FIXES[m])
        note = patch.pop("note")
        old = r.get("pixel_um")
        for k, v in patch.items():
            r[k] = v
        prev = r.get("remark") or ""
        if "aos_px_verify" not in prev:
            r["remark"] = (
                f"{prev} | aos_px_verify: {old}->{r.get('pixel_um')}; {note}"
            ).strip(" |")
        print(f"{m}: px {old}->{r.get('pixel_um')} res {r.get('res_w')}x{r.get('res_h')}")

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
    print("[done]")


if __name__ == "__main__":
    main()
