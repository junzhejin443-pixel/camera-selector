"""Fill remaining NAC MEMRECAM MX-5 / Q2m pixel_um."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "nac_cameras.json"

FIXES: dict[str, dict] = {
    # Official: 4/3" sensor 19.2 mm x 10.8 mm @ 1920x1080 → 10.0 um
    "MEMRECAM Q2m": {
        "pixel_um": 10.0,
        "sensor": "NAC Custom CMOS",
        "note": "NAC Q2m official sensor approx 4/3 in (19.2x10.8 mm) / 1920x1080 = 10 um",
    },
    # M-Cam / M-CamMFT Full HD: same 1920x1080@2000fps, ISO 8k/32k as Q2m;
    # MFT mount implies 4/3" sensor format → same 10 um pitch
    "MEMRECAM MX-5": {
        "pixel_um": 10.0,
        "sensor": "NAC Custom CMOS",
        "note": "MX-5 M-Cam Full HD peer Q2m: 4/3 in MFT-class 1920x1080, ISO 8k/32k → 10 um",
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
