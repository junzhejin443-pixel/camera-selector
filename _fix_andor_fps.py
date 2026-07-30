"""Fill Andor iStar / iXon Life missing full-frame fps from official specs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "andor_cameras.json"

# Exact model name as in JSON
FIXES: dict[str, dict] = {
    "iStar 320T CCD": {
        "fps": 15.9,
        "fps_text": "15.9 fps full frame (max)",
        "data_source_fps": "official_andor_istar_model_selection",
        "note": "andor iStar model table: iStar CCD 320 Max Frame rate 15.9 fps",
    },
    "iStar 334T CCD": {
        "fps": 4.2,
        "fps_text": "4.2 fps full frame (max); higher with binning/crop",
        "data_source_fps": "official_andor_istar_model_selection",
        "note": "andor iStar model table: iStar CCD 334 Max Frame rate 4.2 fps",
    },
    "iStar 340T CCD": {
        "fps": 2.5,
        "fps_text": "2.5 fps full frame (max)",
        "data_source_fps": "official_andor_istar_model_selection",
        "note": "andor iStar model table: iStar CCD 340 Max Frame rate 2.5 fps",
    },
    "iStar sCMOS": {
        "fps": 50.0,
        "fps_text": "up to 50 fps full frame (spec sheets also quote 49 fps); ROI to ~4000 fps",
        "data_source_fps": "official_andor_istar_scmos_product_page",
        "note": "andor iStar sCMOS product: high frame rates up to 50 fps; specs PDF 49 fps full frame",
        "interface": "USB3 Vision",
    },
    "iXon Life 888 EMCCD": {
        "fps": 26.0,
        "fps_text": "26 fps full frame (1024x1024 standard mode)",
        "data_source_fps": "official_andor_ixon_life_specs",
        "note": "iXon Life / Life 888 specs: 26 fps full frame; crop ROI higher",
    },
    "iXon Life 897 EMCCD": {
        "fps": 56.0,
        "fps_text": "56 fps full frame (512x512 standard mode)",
        "data_source_fps": "official_andor_ixon_life_specs",
        "note": "iXon Life 897 / brochure comparison: 56 fps full frame",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        patch = FIXES.get(m)
        if not patch:
            continue
        old = r.get("fps")
        for k, v in patch.items():
            if k == "note":
                continue
            if k == "interface" and r.get("interface"):
                continue
            r[k] = v
        prev = r.get("remark") or ""
        note = patch["note"]
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | fps_fill: {old} -> {r['fps']}; {note}".strip(" |")
        n += 1
        print(f"{m}: {old} -> {r['fps']}")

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
    print(f"[done] filled={n} wrote {PATH}")


if __name__ == "__main__":
    main()
