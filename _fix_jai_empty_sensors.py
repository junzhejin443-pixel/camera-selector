"""Fill JAI cameras missing sensor from official product pages (Sensor Name / Sensors)."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATHS = [
    CLEAN / "jai_linescan_cameras.json",
    CLEAN / "jai_cameras.json",
]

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

# Official jai.com: Sensor Name = Custom for Sweep / Sweep+ CMOS; InGaAs for Wave.
# Use descriptive labels so they are not treated as empty placeholders.
# (prefix_regex or startswith, sensor, vendor, conf, note)
RULES: list[tuple[str, str, str, str, str]] = [
    # Wave SWIR
    (
        r"^WA-1000D",
        "2xInGaAs",
        "JAI",
        "high",
        "jai.com WA-1000D: Sensors=2xInGaAs dual-band SWIR prism; Sensor Name=Custom",
    ),
    (
        r"^WAL-1001",
        "InGaAs",
        "JAI",
        "high",
        "jai.com WAL-1001: Sensors=1xInGaAs SWIR 900-1700nm; Sensor Name=N/A",
    ),
    # Sweep+ RGB+SWIR quad
    (
        r"^SW-4010Q",
        "3xCMOS+InGaAs",
        "JAI",
        "high",
        "jai.com SW-4010Q: Sensors=3x CMOS + 1x InGaAs RGB+SWIR prism; Sensor Name=Custom",
    ),
    # Sweep+ / Sweep 4-band R-G-B-NIR prism (Q)
    (
        r"^SW-4000Q",
        "JAI Custom 4-CMOS",
        "JAI",
        "high",
        "jai.com SW-4000Q: prism multi-sensor; Sensor Name=Custom (4-band class)",
    ),
    (
        r"^SW-8000Q",
        "JAI Custom 4-CMOS",
        "JAI",
        "high",
        "jai.com SW-8000Q: prism multi-sensor; Sensor Name=Custom (4-band class)",
    ),
    # Sweep+ 3-CMOS RGB prism (T / TL)
    (
        r"^SW-4000T",
        "JAI Custom 3-CMOS",
        "JAI",
        "high",
        "jai.com SW-4000T/TL: Sensors=3xCMOS RGB prism; Sensor Name=Custom",
    ),
    (
        r"^SW-8000T",
        "JAI Custom 3-CMOS",
        "JAI",
        "high",
        "jai.com SW-8000T: Sensors=3xCMOS RGB prism; Sensor Name=Custom",
    ),
    # Sweep mono Custom CMOS
    (
        r"^SW-4000M",
        "JAI Custom CMOS",
        "JAI",
        "high",
        "jai.com SW-4000M: Sensors=1xCMOS; Sensor Name=Custom; 7.5um 4K line",
    ),
    (
        r"^SW-8000M",
        "JAI Custom CMOS",
        "JAI",
        "high",
        "jai.com SW-8000M: Sensors=1xCMOS; Sensor Name=Custom; 3.75um 8K line",
    ),
]


def is_empty(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return (not t) or t.lower() in PLACEHOLDERS


def match(model: str) -> tuple[str, str, str, str] | None:
    for pat, sensor, vendor, conf, note in RULES:
        if re.match(pat, model, re.I):
            return sensor, vendor, conf, note
    return None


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


def process(path: Path) -> tuple[int, list[str]]:
    if not path.exists():
        return 0, []
    rows = json.loads(path.read_text(encoding="utf-8"))
    filled = 0
    still: list[str] = []
    by: dict[str, int] = {}

    for r in rows:
        if not is_empty(r.get("sensor")):
            continue
        model = (r.get("model") or "").strip()
        hit = match(model)
        if not hit:
            still.append(model)
            continue
        sensor, vendor, conf, note = hit
        old = r.get("sensor")
        r["sensor"] = sensor
        r["sensor_manufacturer"] = vendor
        r["chip_vendor_guess"] = vendor
        r["sensor_confidence"] = conf
        r["sensor_source"] = note
        if "InGaAs" in sensor:
            r["sensor_type"] = r.get("sensor_type") or "SWIR"
        prev = r.get("remark") or ""
        tag = f"sensor_fill: {old!r} -> {sensor}; {note}"
        if "sensor_fill" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        filled += 1
        by[sensor] = by.get(sensor, 0) + 1
        print(f"  {model}: {old!r} -> {sensor}")

    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(path, rows)
    print(f"[{path.name}] filled={filled} still={still}")
    for s, n in sorted(by.items(), key=lambda x: -x[1]):
        print(f"  {n:3d}  {s}")
    return filled, still


def main() -> None:
    total = 0
    all_still: list[str] = []
    for p in PATHS:
        f, s = process(p)
        total += f
        all_still.extend(s)
    print(f"[done] total_filled={total} still_empty={all_still}")


if __name__ == "__main__":
    main()
