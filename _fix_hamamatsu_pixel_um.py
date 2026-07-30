"""Fill Hamamatsu X-ray line/TDI pixel_um from official 0.4 mm pitch."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "hamamatsu_linescan_cameras.json"
)

# Official Hamamatsu: pixel pitch 0.4 mm = 400 µm for these X-ray detectors.
# C17300 TDI-CMOS: "Pixel pitch 0.4 mm"
# C11800 / C14300 / C14960 line scan: 0.4 mm pitch (also matches detection_width / pixels)
FIXES: dict[str, dict] = {
    # C17300 TDI
    "C17300-30UP": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C17300 official pixel pitch 0.4 mm (307.5 mm / 768)",
    },
    "C17300-40UP": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C17300 official pixel pitch 0.4 mm (410 mm / 1024)",
    },
    "C17300-60UP": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C17300 official pixel pitch 0.4 mm (615 mm / 1536)",
    },
    # C11800 dual energy line scan
    "C11800-08": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C11800 0.4 mm pitch (409.6 mm / 1024); matches line_rate remark",
    },
    "C11800-09": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C11800 0.4 mm pitch (460.8 mm / 1152)",
    },
    # C14300 line scan
    "C14300-05U": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C14300 official pitch 400 um (256 mm / 640)",
    },
    "C14300-08U": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C14300 official pitch 400 um (409.6 mm / 1024)",
    },
    "C14300-12U": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C14300 official pitch 400 um (614.4 mm / 1536)",
    },
    # C14960 line scan
    "C14960-14C": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C14960 0.4 mm pitch (716.8 mm / 1792)",
    },
    "C14960-16C": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C14960 0.4 mm pitch (819.2 mm / 2048)",
    },
    "C14960-18C": {
        "pixel_um": 400.0,
        "note": "Hamamatsu C14960 0.4 mm pitch (921.6 mm / 2304)",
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
