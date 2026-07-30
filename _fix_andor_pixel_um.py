"""Fill Andor pixel_um from Oxford Instruments / Andor official specs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "andor_cameras.json"

FIXES: dict[str, dict] = {
    # iStar intensified CCD — CCD pixel size (fiber-coupled intensifier)
    "iStar 320T CCD": {
        "pixel_um": 26.0,
        "note": "Andor iStar 320T official CCD pixel 26 um x 26 um @ 1024x256",
    },
    "iStar 334T CCD": {
        "pixel_um": 13.0,
        "note": "Andor iStar 334T official effective CCD pixel 13 um (1:1 taper) @ 1024x1024",
    },
    # iXon EMCCD 888 = 13 um; 897 = 16 um (Life / Ultra / Blue same sensors)
    "iXon Life 888 EMCCD": {
        "pixel_um": 13.0,
        "sensor": "e2v CCD201",
        "note": "Andor iXon 888 family official 13 um x 13 um @ 1024x1024",
    },
    "iXon Life 897 EMCCD": {
        "pixel_um": 16.0,
        "sensor": "e2v CCD97",
        "note": "Andor iXon 897 family official 16 um x 16 um @ 512x512",
    },
    "iXon Ultra 888 EMCCD": {
        "pixel_um": 13.0,
        "sensor": "e2v CCD201",
        "note": "Andor iXon Ultra 888 official 13 um x 13 um",
    },
    "iXon Ultra 897 EMCCD": {
        "pixel_um": 16.0,
        "sensor": "e2v CCD97",
        "note": "Andor iXon Ultra 897 official 16 um x 16 um",
    },
    "iXon Ultra Blue 888 EMCCD": {
        "pixel_um": 13.0,
        "sensor": "e2v CCD201",
        "note": "Andor iXon Ultra Blue 888 same 13 um sensor as Ultra 888",
    },
    "iXon Ultra Blue 897 EMCCD": {
        "pixel_um": 16.0,
        "sensor": "e2v CCD97",
        "note": "Andor iXon Ultra Blue 897 same 16 um sensor as Ultra 897",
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
