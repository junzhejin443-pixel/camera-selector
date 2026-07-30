"""Fix Inovance sensor mislabels verified against official specs + chip datasheets."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATH = CLEAN / "inovance_cameras.json"

# Official inovance-iv params (res/pixel/fps/shutter) + industry PN match.
# Site list/detail often omit sensor PN; previous tags were wrong enrichment.
FIXES: dict[str, dict] = {
    # INV6464 31.4MP 6464x4852 3.45um Global M58 4fps -> IMX342 (not IMX264/265)
    "INV6464-4GM": {
        "sensor": "IMX342",
        "res_w": 6464,
        "res_h": 4852,
        "res_text": "6464x4852",
        "pixel_um": 3.45,
        "mp": 31.4,
        "fps": 4.0,
        "shutter": "Global",
        "optical_format": "APS-C",
        "lens_mount": "M58",
        "note": "official 6464x4852 3.45um Global 4fps M58; IMX342 (was IMX265)",
    },
    "INV6464-4GC": {
        "sensor": "IMX342",
        "res_w": 6464,
        "res_h": 4852,
        "res_text": "6464x4852",
        "pixel_um": 3.45,
        "mp": 31.4,
        "fps": 4.0,
        "shutter": "Global",
        "optical_format": "APS-C",
        "lens_mount": "M58",
        "note": "official 6464x4852 3.45um Global 4fps M58; IMX342 (was IMX264)",
    },
    # INV9344 65.4MP 9344x7000 3.2um Global -> GMAX3265 (not IMX411 141MP RS)
    "INV9344-2GM": {
        "sensor": "GMAX3265",
        "res_w": 9344,
        "res_h": 7000,
        "res_text": "9344x7000",
        "pixel_um": 3.2,
        "mp": 65.4,
        "fps": 2.0,
        "shutter": "Global",
        "optical_format": '2.3"',
        "lens_mount": "M58",
        "interface": "GigE Vision",
        "note": "official 9344x7000 3.2um Global 2fps; GMAX3265 (was IMX411)",
    },
    "INV9344-17GM": {
        "sensor": "GMAX3265",
        "res_w": 9344,
        "res_h": 7000,
        "res_text": "9344x7000",
        "pixel_um": 3.2,
        "mp": 65.4,
        "fps": 17.0,
        "shutter": "Global",
        "optical_format": '2.3"',
        "lens_mount": "M58",
        "interface": "10GigE",
        "note": "INV9344 family 10GigE model; GMAX3265 (was IMX411)",
    },
    # IC0600 3072x2048 2.4um Rolling 1/1.8 -> IMX178 (not IMX252 3.2MP GS)
    "IC0600GM": {
        "sensor": "IMX178",
        "res_w": 3072,
        "res_h": 2048,
        "res_text": "3072x2048",
        "pixel_um": 2.4,
        "mp": 6.3,
        "shutter": "Rolling",
        "optical_format": '1/1.8"',
        "note": "table 3072x2048 2.4um Rolling 1/1.8; IMX178 (was IMX252)",
    },
    "IC0600GC": {
        "sensor": "IMX178",
        "res_w": 3072,
        "res_h": 2048,
        "res_text": "3072x2048",
        "pixel_um": 2.4,
        "mp": 6.3,
        "shutter": "Rolling",
        "optical_format": '1/1.8"',
        "note": "table 3072x2048 2.4um Rolling 1/1.8; IMX178 (was IMX252)",
    },
    # IC0030 640x480 4.8um Global 1/4 -> PYTHON300 (not IMX222 1080p)
    "IC0030GM": {
        "sensor": "PYTHON300",
        "res_w": 640,
        "res_h": 480,
        "res_text": "640x480",
        "pixel_um": 4.8,
        "mp": 0.3,
        "shutter": "Global",
        "optical_format": '1/4"',
        "note": "table 640x480 4.8um Global 1/4; PYTHON300 (was IMX222)",
    },
    "IC0030GC": {
        "sensor": "PYTHON300",
        "res_w": 640,
        "res_h": 480,
        "res_text": "640x480",
        "pixel_um": 4.8,
        "mp": 0.3,
        "shutter": "Global",
        "optical_format": '1/4"',
        "note": "table 640x480 4.8um Global 1/4; PYTHON300 (was IMX222)",
    },
}


def mk(m: str | None) -> str:
    return re.sub(r"\s+", "", (m or "").upper())


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    by = {mk(k): v for k, v in FIXES.items()}
    n = 0
    for r in rows:
        patch = by.get(mk(r.get("model")))
        if not patch:
            continue
        old = r.get("sensor")
        for k, v in patch.items():
            if k == "note":
                continue
            r[k] = v
        r["chip_vendor_guess"] = guess_sensor_vendor(r.get("sensor") or "")
        r["sensor_confidence"] = "high"
        r["sensor_source"] = "official_params_res_pixel_match"
        prev = r.get("remark") or ""
        note = patch["note"]
        if "sensor_fix" not in prev:
            r["remark"] = f"{prev} | sensor_fix: {old} -> {r['sensor']}; {note}".strip(
                " |"
            )
        n += 1
        print(f"fixed {r['model']}: {old} -> {r['sensor']} fps={r.get('fps')} sh={r.get('shutter')}")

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
    print(f"[done] fixed={n} wrote {PATH}")


if __name__ == "__main__":
    main()
