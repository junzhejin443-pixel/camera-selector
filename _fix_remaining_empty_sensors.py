"""Fill the last residual no-sensor cameras across brands."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"

PLACEHOLDERS = {
    "",
    "n/a",
    "na",
    "unknown",
    "unk",
    "none",
    "null",
    "-",
    "--",
    "定制",
    "custom",
    "待确认",
    "未知",
    "tbd",
    "?",
    "？",
}

# (clean_file, model_regex, sensor, vendor, conf, note, optional pixel_um override)
RULES: list[tuple[str, str, str, str, str, str, float | None]] = [
    # AOS high-speed proprietary
    (
        "aos_cameras.json",
        r"^J-PRI",
        "AOS Custom CMOS",
        "AOS",
        "high",
        "AOS J-PRI official: proprietary 5MP 2560x1920 7.8um high-speed CMOS",
        None,
    ),
    (
        "aos_cameras.json",
        r"^L-PRI",
        "AOS Custom CMOS",
        "AOS",
        "high",
        "AOS L-PRI official: proprietary Full HD ~1920x1080 10um high-speed CMOS",
        None,
    ),
    # Andor ZL41 = next-gen Zyla sCMOS (CIS2020 lineage for 6.5um class)
    (
        "andor_cameras.json",
        r"^ZL41 Cell",
        "CIS2020A",
        "Fairchild/onsemi",
        "medium_high",
        "Andor ZL41 Cell sCMOS next-gen Zyla; 2048x2048 6.5um class = CIS2020A lineage",
        None,
    ),
    (
        "andor_cameras.json",
        r"^ZL41 Wave",
        "CIS2020A",
        "Fairchild/onsemi",
        "medium_high",
        "Andor ZL41 Wave sCMOS next-gen Zyla physical sciences; 6.5um sCMOS CIS2020 lineage",
        None,
    ),
    # BlueVision SWIR line
    (
        "bluevision_cameras.json",
        r"^BV-C3103",
        "InGaAs",
        "Unknown",
        "high",
        "BlueVision official: 0.5K InGaAs SWIR line 512x1 25um 900-1700nm",
        None,
    ),
    (
        "bluevision_cameras.json",
        r"^BV-C3105",
        "InGaAs",
        "Unknown",
        "high",
        "BlueVision official: 0.5K InGaAs SWIR line 512x1 25um (CL)",
        None,
    ),
    # DALSA Piranha4 8k ~7um -> Gpixel GL7008 class
    (
        "dalsa_linescan_cameras.json",
        r"^P4-CC-08k050",
        "GL7008",
        "Gpixel",
        "high",
        "Teledyne Piranha4 8k 7.04um mono/color line; matches Gpixel GL7008 8192@7um class",
        None,
    ),
    (
        "dalsa_linescan_cameras.json",
        r"^P4-CM-08k070",
        "GL7008",
        "Gpixel",
        "high",
        "Teledyne Piranha4 8k 7.04um mono line; matches Gpixel GL7008 8192@7um class",
        None,
    ),
    # also try area file name variants
    (
        "dalsa_cameras.json",
        r"^P4-CC-08k050",
        "GL7008",
        "Gpixel",
        "high",
        "Teledyne Piranha4 8k 7.04um; GL7008 class",
        None,
    ),
    (
        "dalsa_cameras.json",
        r"^P4-CM-08k070",
        "GL7008",
        "Gpixel",
        "high",
        "Teledyne Piranha4 8k 7.04um; GL7008 class",
        None,
    ),
    # OPT 8k line 5um
    (
        "opt_cameras.json",
        r"^OPT-CL1-C8",
        "GL5008",
        "Gpixel",
        "medium_high",
        "OPT 8320x1 5um line-scan class ≈ Gpixel GL5008 8k@5um (catalog 8320 ~8192)",
        None,
    ),
    (
        "opt_linescan_cameras.json",
        r"^OPT-CL1-C8",
        "GL5008",
        "Gpixel",
        "medium_high",
        "OPT 8320x1 5um line-scan class ≈ Gpixel GL5008 8k@5um",
        None,
    ),
    # 大华/华睿 A9A27 12MP GS — res matches GMAX3412; catalog 2.5um likely mis-pitch (GMAX3412=3.4)
    (
        "dahua_cameras.json",
        r"^A9A27[CM]X703",
        "GMAX3412",
        "Gpixel",
        "medium_high",
        "4096x3072 GS exact GMAX3412; pixel_um 2.5->3.4 (Gpixel official 3.4um); was bare 定制",
        3.4,
    ),
    # 度申
    (
        "do3think_cameras.json",
        r"^DSV501M-H",
        "AR0521",
        "onsemi",
        "medium_high",
        "2568x1920@2.2um ≈ onsemi AR0521 2592x1944@2.2; peer 度申 M2S502 uses AR0521",
        None,
    ),
    # 欧姆龙
    (
        "omron_cameras.json",
        r"^STC-HD853HDMI",
        "IMX274",
        "Sony",
        "high",
        "Omron official: Sensor Name IMX274; 3840x2160 1.62um 1/2.5\" rolling 4K HDMI",
        None,
    ),
]


def is_empty(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return (not t) or t.lower() in PLACEHOLDERS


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


def main() -> None:
    total = 0
    by: dict[str, int] = {}
    touched_files: set[str] = set()
    file_rows: dict[str, list] = {}

    # group rules by file
    for fname, pat, sensor, vendor, conf, note, px in RULES:
        path = CLEAN / fname
        if not path.exists():
            continue
        if fname not in file_rows:
            file_rows[fname] = json.loads(path.read_text(encoding="utf-8"))
        rows = file_rows[fname]
        for r in rows:
            if not is_empty(r.get("sensor")):
                continue
            model = (r.get("model") or "").strip()
            if not re.match(pat, model, re.I):
                continue
            old = r.get("sensor")
            r["sensor"] = sensor
            r["sensor_manufacturer"] = vendor
            r["chip_vendor_guess"] = vendor
            r["sensor_confidence"] = conf
            r["sensor_source"] = note
            if px is not None:
                old_px = r.get("pixel_um")
                r["pixel_um"] = px
                note = f"{note}; pixel_um {old_px}->{px}"
            if "InGaAs" in sensor:
                r["sensor_type"] = r.get("sensor_type") or "SWIR"
            prev = r.get("remark") or ""
            tag = f"sensor_fill: {old!r} -> {sensor}; {note}"
            if "sensor_fill" not in prev:
                r["remark"] = f"{prev} | {tag}".strip(" |")
            total += 1
            by[sensor] = by.get(sensor, 0) + 1
            touched_files.add(fname)
            print(f"  [{fname}] {model}: {old!r} -> {sensor}")

    for fname in touched_files:
        path = CLEAN / fname
        rows = file_rows[fname]
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        write_csv(path, rows)

    print(f"[done] filled={total}")
    for s, n in sorted(by.items(), key=lambda x: -x[1]):
        print(f"  {n:3d}  {s}")


if __name__ == "__main__":
    main()
