"""Fill PCO dimax cameras missing sensor — official proprietary CMOS."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "pco_cameras.json"
)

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

# Excelitas/PCO manuals: image sensor = proprietary CMOS (11 um class for dimax family)
RULES: list[tuple[str, str, str, str, str]] = [
    (
        r"^pco\.dimax 3\.6",
        "PCO Custom CMOS",
        "PCO",
        "high",
        "Excelitas pco.dimax 3.6 ST/DS: advanced/proprietary high-speed CMOS 1984x1808 11um",
    ),
    (
        r"^pco\.dimax cs",
        "PCO Custom CMOS",
        "PCO",
        "high",
        "Excelitas pco.dimax cs series: proprietary high-speed CMOS 11um (cs1/cs3/cs4)",
    ),
    (
        r"^pco\.dimax",
        "PCO Custom CMOS",
        "PCO",
        "high",
        "PCO dimax family user manual: image sensor = proprietary CMOS",
    ),
]


def is_empty(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return (not t) or t.lower() in PLACEHOLDERS


def match(model: str):
    for pat, sensor, vendor, conf, note in RULES:
        if re.match(pat, model, re.I):
            return sensor, vendor, conf, note
    return None


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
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
        prev = r.get("remark") or ""
        tag = f"sensor_fill: {old!r} -> {sensor}; {note}"
        if "sensor_fill" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        filled += 1
        by[sensor] = by.get(sensor, 0) + 1
        print(f"  {model}: {old!r} -> {sensor}")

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

    print(f"[done] filled={filled} still={still}")
    for s, n in sorted(by.items(), key=lambda x: -x[1]):
        print(f"  {n:3d}  {s}")


if __name__ == "__main__":
    main()
