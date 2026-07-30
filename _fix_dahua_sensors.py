"""Fill empty 大华/华睿 (iRAYPLE) area-scan sensors via official fingerprint + peer PN.

Rules (empty sensor only):
  - A3138*/AE3138*/AH3138*/AB3138* 1280x1024@4.0 1/2.7 Global → SC130GS
    (iRAYPLE datasheet Sensor=SS; SmartSens SC130GS exact match)
  - AE3139* 1280x1024@4.8 → PYTHON1300 (sibling A3139 already tagged)
  - Sony Pregius-S/Pregius by res×pixel peer consensus
  - AE5208* 1600x1200@3.45 → SC235 (Hik MV-CU020 peer exact)
  - AH3A29* 4096x3024@~2.0 → IMX226 (sibling A3A20; 1.85~2.0)
  - AX5E07* 7008x7000@3.2 → GMAX3249; 9344x5000 / 9280x4992@3.2 → GMAX3265 ROI
  - A9A27* 4096x3072@2.5 official "Customized" → leave empty (no public PN)
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATH = CLEAN / "dahua_cameras.json"

GENERIC = {
    "",
    "定制",
    "customized",
    "customization",
    "cmos",
    "ccd",
    "scmos",
    "emccd",
    "intensified ccd",
    "teledyne e2v ccd",
}


def fnum(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"[\d.]+", str(v))
        return float(m.group(0)) if m else None


def empty_sensor(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return not t or t.lower() in GENERIC


# (res_w, res_h, pixel_um_rounded_2) -> (sensor, shutter, source, confidence, note)
FINGERPRINT: dict[tuple[int, int, float], tuple[str, str | None, str, str, str]] = {
    (1280, 1024, 4.0): (
        "SC130GS",
        "Global",
        "irayple_datasheet_SS_plus_SC130GS_params",
        "high",
        "A3138 datasheet Sensor=SS 1/2.7 4.0um 1280x1024 GS → SmartSens SC130GS",
    ),
    (1280, 1024, 4.8): (
        "PYTHON1300",
        "Global",
        "sibling_A3139_plus_peer",
        "high",
        "AE3139 4.8um; A3139 already PYTHON1300; industry peer PYTHON1300",
    ),
    (720, 540, 6.9): (
        "IMX287",
        "Global",
        "peer_res_pixel",
        "high",
        "720x540@6.9 → Sony IMX287 (IMX297 alt; IMX287 majority)",
    ),
    (720, 544, 6.9): (
        "IMX287",
        "Global",
        "peer_res_pixel",
        "high",
        "720x544@6.9 ≈ IMX287 720x540 class",
    ),
    (1440, 1080, 3.45): (
        "IMX273",
        "Global",
        "peer_res_pixel",
        "high",
        "1440x1080@3.45 → Sony IMX273",
    ),
    (1440, 1088, 3.45): (
        "IMX273",
        "Global",
        "peer_res_pixel",
        "high",
        "1440x1088@3.45 → Sony IMX273",
    ),
    (1600, 1200, 3.45): (
        "SC235",
        "Global",
        "peer_hik_SC235_exact",
        "high",
        "1600x1200@3.45 Global → SmartSens SC235 (Hik MV-CU020)",
    ),
    (1624, 1240, 3.45): (
        "IMX430",
        "Global",
        "peer_res_pixel",
        "high",
        "1624x1240@3.45 → Sony IMX430",
    ),
    (2048, 1536, 3.45): (
        "IMX265",
        "Global",
        "peer_res_pixel",
        "high",
        "2048x1536@3.45 GigE-class → Sony IMX265 (IMX252 is higher-speed sibling)",
    ),
    (2448, 2048, 3.45): (
        "IMX264",
        "Global",
        "peer_res_pixel",
        "high",
        "2448x2048@3.45 ~24fps → Sony IMX264 (IMX250 higher-speed sibling)",
    ),
    (4096, 2460, 3.45): (
        "IMX304",
        "Global",
        "peer_res_pixel",
        "high",
        "4096x2460@3.45 → Sony IMX304",
    ),
    (4096, 3024, 2.0): (
        "IMX226",
        "Rolling",
        "sibling_A3A20_IMX226_plus_params",
        "high",
        "4096x3024@~2.0 ≈ IMX226 12MP 1.85um; sibling A3A20/AH3A* = IMX226",
    ),
    (4096, 3024, 1.998): (
        "IMX226",
        "Rolling",
        "sibling_A3A20_IMX226_plus_params",
        "high",
        "4096x3024@1.998 ≈ IMX226; sibling A3A20 = IMX226",
    ),
    (9344, 5000, 3.2): (
        "GMAX3265",
        "Global",
        "gmax3265_roi_plus_die_size",
        "high",
        "9344x5000@3.2 die 29.0x16mm = GMAX3265 height-ROI (full 9344x7000)",
    ),
    (9280, 4992, 3.2): (
        "GMAX3265",
        "Global",
        "gmax3265_roi_plus_die_size",
        "high",
        "9280x4992@3.2 ≈ GMAX3265 ROI (sibling AX5F57 full GMAX3265)",
    ),
    (7008, 7000, 3.2): (
        "GMAX3249",
        "Global",
        "gmax3249_native_plus_peer",
        "high",
        "7008x7000@3.2 native GMAX3249; peers Adimec/Luster",
    ),
}


def fingerprint(r: dict) -> tuple[int, int, float] | None:
    w, h, px = fnum(r.get("res_w")), fnum(r.get("res_h")), fnum(r.get("pixel_um"))
    if w is None or h is None or px is None:
        return None
    return (int(w), int(h), round(px, 2))


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    skipped_custom = []
    unmatched = []
    for r in rows:
        if not empty_sensor(r.get("sensor")):
            continue
        fp = fingerprint(r)
        if fp is None:
            unmatched.append((r.get("model"), None))
            continue
        # also try rounded 2.0 for 1.998
        rule = FINGERPRINT.get(fp)
        if not rule and fp[2] and abs(fp[2] - 2.0) < 0.01:
            rule = FINGERPRINT.get((fp[0], fp[1], 2.0))
        if not rule:
            # official customized with no public PN
            if fp == (4096, 3072, 2.5):
                skipped_custom.append(r.get("model"))
            else:
                unmatched.append((r.get("model"), fp))
            continue
        sensor, shutter, source, conf, note = rule
        old = r.get("sensor")
        r["sensor"] = sensor
        r["chip_vendor_guess"] = guess_sensor_vendor(sensor) or r.get("chip_vendor_guess")
        r["sensor_confidence"] = conf
        r["sensor_source"] = source
        r["_sensor_source"] = source
        if shutter and not r.get("shutter"):
            r["shutter"] = shutter
        prev = r.get("remark") or ""
        if "sensor_fill" not in prev:
            r["remark"] = f"{prev} | sensor_fill: {old} -> {sensor}; {note}".strip(" |")
        n += 1
        print(f"fill {r['model']}: -> {sensor} fp={fp}")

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

    still = sum(1 for r in rows if empty_sensor(r.get("sensor")))
    print(f"[done] filled={n} still_empty={still} wrote {PATH}")
    if skipped_custom:
        print(f"skipped official-customized (no public PN): {skipped_custom}")
    if unmatched:
        print(f"unmatched: {unmatched}")


if __name__ == "__main__":
    main()
