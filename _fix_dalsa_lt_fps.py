"""Fill Teledyne Lumenera LT225/LT425 missing fps + resolution.

Official:
  LT225*: CMV2000 2048x1088 5.5um → 170 fps full res (USB3)
  LT425*: CMV4000 2048x2048 → 90 fps full res (USB3)
Sources: Teledyne product page LT225M; Lt225/Lt425 datasheets (kosinc etc.)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "dalsa_cameras.json"

# model prefix or exact
FIXES: dict[str, dict] = {
    "LT225C": {
        "fps": 170.0,
        "res_w": 2048,
        "res_h": 1088,
        "res_text": "2048x1088",
        "pixel_um": 5.5,
        "mp": 2.23,
        "optical_format": '2/3"',
        "shutter": "Global",
        "fps_text": "170 fps at full resolution",
        "data_source_fps": "official_lt225_datasheet",
        "note": "Lt225 datasheet / Teledyne page: 170 fps full res CMV2000 2048x1088",
    },
    "LT225M": {
        "fps": 170.0,
        "res_w": 2048,
        "res_h": 1088,
        "res_text": "2048x1088",
        "pixel_um": 5.5,
        "mp": 2.23,
        "optical_format": '2/3"',
        "shutter": "Global",
        "fps_text": "170 fps at full resolution",
        "data_source_fps": "official_lt225_datasheet",
        "note": "LT225M product page Sensor AMS CMV2000 2048x1088 5.5um; datasheet 170 fps",
    },
    "LT225M-NIR": {
        "fps": 170.0,
        "res_w": 2048,
        "res_h": 1088,
        "res_text": "2048x1088",
        "pixel_um": 5.5,
        "mp": 2.23,
        "optical_format": '2/3"',
        "shutter": "Global",
        "fps_text": "170 fps at full resolution (NIR variant same rate class)",
        "data_source_fps": "official_lt225_datasheet_nir_sibling",
        "note": "LT225M-NIR: same CMV2000 platform as LT225M 170 fps",
    },
    "LT425C": {
        "fps": 90.0,
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "pixel_um": 5.5,
        "mp": 4.19,
        "optical_format": '1"',
        "shutter": "Global",
        "fps_text": "90 fps at full resolution",
        "data_source_fps": "official_lt425_datasheet",
        "note": "Lt425 datasheet: 90 fps full resolution CMV4000",
    },
    "LT425M": {
        "fps": 90.0,
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "pixel_um": 5.5,
        "mp": 4.19,
        "optical_format": '1"',
        "shutter": "Global",
        "fps_text": "90 fps at full resolution",
        "data_source_fps": "official_lt425_datasheet",
        "note": "Lt425 datasheet / product family: 90 fps full resolution",
    },
    "LT425M-NIR": {
        "fps": 90.0,
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "pixel_um": 5.5,
        "mp": 4.19,
        "optical_format": '1"',
        "shutter": "Global",
        "fps_text": "90 fps at full resolution (NIR variant same rate class)",
        "data_source_fps": "official_lt425_datasheet_nir_sibling",
        "note": "LT425M-NIR: same CMV4000 platform as LT425M 90 fps",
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
            r[k] = v
        prev = r.get("remark") or ""
        note = patch["note"]
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | fps_fill: {old} -> {r['fps']}; {note}".strip(" |")
        n += 1
        print(
            f"{m}: fps {old} -> {r['fps']} res={r['res_w']}x{r['res_h']} px={r['pixel_um']}"
        )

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
