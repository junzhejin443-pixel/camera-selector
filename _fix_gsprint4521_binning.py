"""Correct high-speed SH6 / MARS-513 to GSPRINT4521 (2x2 bin), and Luster SH3 to GSPRINT4501.

Logic (user-confirmed):
  GSPRINT4521 native 5120x4096 @ 4.5 um
  2x2 binning (or ROI~4032 rows then bin) -> 2560x2016 @ 9 um effective

  SH3 / GSPRINT4501: 1280x1024 @ 14.6 um (native, not PYTHON1300)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"

# (file, model_substr or exact match fn, new sensor, vendor, conf, note, keep_px)
UPDATES: list[tuple[str, str, str, str, str, str]] = [
    # Daheng MARS-513 (was Daheng Custom CMOS)
    (
        "daheng_cameras.json",
        "MARS-513-940X2",
        "GSPRINT4521",
        "Gpixel",
        "high",
        "user/platform: GSPRINT4521 native 5120x4096@4.5um + 2x2 bin => 2560x2016@9um effective; was Custom CMOS",
    ),
    # Luster SH6-504 / SH6-505 (was Custom CMOS)
    (
        "luster_cameras.json",
        "SH6-504",
        "GSPRINT4521",
        "Gpixel",
        "high",
        "same platform as 深视 SH6-504/505: GSPRINT4521 2x2 bin 2560x2016@9um; was Custom CMOS",
    ),
    (
        "luster_cameras.json",
        "SH6-505",
        "GSPRINT4521",
        "Gpixel",
        "high",
        "same platform as 深视 SH6-505: GSPRINT4521 2x2 bin 2560x2016@9um; was Luster Custom CMOS",
    ),
    # Luster SH3 / SH6-11x mis-tagged PYTHON1300 but 14.6um = GSPRINT4501
    (
        "luster_cameras.json",
        "SH3-108",
        "GSPRINT4501",
        "Gpixel",
        "high",
        "1280x1024@14.6um = GSPRINT4501 (not PYTHON1300@4.8); peer 深视 SH3 / 千眼狼 S13xx",
    ),
    (
        "luster_cameras.json",
        "SH6-113",
        "GSPRINT4501",
        "Gpixel",
        "high",
        "1280x1024@14.6um = GSPRINT4501 (not PYTHON1300); peer 深视 SH6-113",
    ),
    (
        "luster_cameras.json",
        "SH6-116",
        "GSPRINT4501",
        "Gpixel",
        "high",
        "1280x1024@14.6um = GSPRINT4501 (not PYTHON1300); peer 深视 SH6-116",
    ),
]


def write_csv(path: Path, rows: list[dict]) -> None:
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def apply_file(fname: str, prefix: str, sensor: str, vendor: str, conf: str, note: str) -> int:
    path = CLEAN / fname
    if not path.exists():
        print(f"[skip] missing {fname}")
        return 0
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        model = (r.get("model") or "").strip()
        if not model.startswith(prefix) and prefix not in model:
            continue
        # only touch SH6-504 series / exact family
        if prefix == "SH6-504" and "SH6-504" not in model:
            continue
        if prefix == "SH6-505" and not model.startswith("SH6-505"):
            continue
        old = r.get("sensor")
        if old == sensor and "GSPRINT4521" in note and "bin" in (r.get("remark") or ""):
            # already corrected with bin note
            pass
        r["sensor"] = sensor
        r["sensor_manufacturer"] = vendor
        r["chip_vendor_guess"] = vendor
        r["sensor_confidence"] = conf
        r["sensor_source"] = note
        if sensor == "GSPRINT4521" and float(r.get("pixel_um") or 0) >= 8:
            r["sensor_note"] = (
                "native 5120x4096 (or ~5120x4032 ROI) @4.5um; mode 2x2 binning; "
                f"output {r.get('res_w')}x{r.get('res_h')} effective pixel {r.get('pixel_um')}um; Global shutter"
            )
        if sensor == "GSPRINT4501":
            r["sensor_note"] = "native GSPRINT4501 1280x1024 @14.6um Global shutter"
        prev = r.get("remark") or ""
        tag = f"sensor_fix: {old!r} -> {sensor}; {note}"
        if "sensor_fix: " not in prev or sensor not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        print(f"  [{fname}] {model}: {old!r} -> {sensor}")
    if n:
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        write_csv(path, rows)
    return n


def ensure_sszn_bin_note() -> int:
    """Add binning note to 深视 SH6-504/505 if missing (sensor already GSPRINT4521)."""
    path = CLEAN / "sszn_cameras.json"
    if not path.exists():
        return 0
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        model = (r.get("model") or "").strip()
        if model not in ("SH6-504", "SH6-505"):
            continue
        if (r.get("sensor") or "").upper() != "GSPRINT4521":
            r["sensor"] = "GSPRINT4521"
            r["sensor_manufacturer"] = "Gpixel"
            r["chip_vendor_guess"] = "Gpixel"
        note = (
            "native 5120x4096 (or ~5120x4032 ROI) @4.5um; mode 2x2 binning; "
            f"output {r.get('res_w')}x{r.get('res_h')} effective pixel {r.get('pixel_um')}um; Global shutter"
        )
        if r.get("sensor_note") != note:
            r["sensor_note"] = note
            r["sensor_source"] = (
                "platform: GSPRINT4521 + 2x2 binning (aligned with MARS-513 / Luster SH6-505)"
            )
            r["sensor_confidence"] = "high"
            prev = r.get("remark") or ""
            tag = "sensor_note: GSPRINT4521 2x2 binning documented"
            if "2x2 binning" not in prev:
                r["remark"] = f"{prev} | {tag}".strip(" |")
            n += 1
            print(f"  [sszn_cameras.json] {model}: note refreshed (GSPRINT4521 2x2 bin)")
    if n:
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        write_csv(path, rows)
    return n


def main() -> None:
    total = 0
    for fname, prefix, sensor, vendor, conf, note in UPDATES:
        total += apply_file(fname, prefix, sensor, vendor, conf, note)
    total += ensure_sszn_bin_note()
    print(f"[done] updated={total}")


if __name__ == "__main__":
    main()
