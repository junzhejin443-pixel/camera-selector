"""Fill Photron cameras missing sensor — proprietary custom CMOS (official)."""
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
    / "photron_cameras.json"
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

# Official datasheets: Sensor Type = Proprietary / Advanced CMOS (Photron design).
# Orion S40: BSI CMOS + CDS (first high-speed camera with both).
RULES: list[tuple[str, str, str, str, str]] = [
    (
        r"^FASTCAM Orion S40",
        "Photron BSI CMOS",
        "Photron",
        "high",
        "official Orion: 1.3MP BSI CMOS + CDS; 1280x1024 @31,250fps; proprietary",
    ),
    (
        r"^FASTCAM Mini AX",
        "Photron Custom CMOS",
        "Photron",
        "high",
        "official Mini AX: proprietary advanced CMOS 1024x1024 20um (peer Nova S series)",
    ),
    (
        r"^FASTCAM Mini UX",
        "Photron Custom CMOS",
        "Photron",
        "high",
        "official Mini UX: proprietary advanced CMOS 1280x1024 10um",
    ),
    (
        r"^FASTCAM Mini WX",
        "Photron Custom CMOS",
        "Photron",
        "high",
        "official Mini WX: proprietary CMOS 2048x2048 10um",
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
            # fallback for any remaining Photron empties
            if model.upper().startswith("FASTCAM"):
                sensor, vendor, conf, note = (
                    "Photron Custom CMOS",
                    "Photron",
                    "high",
                    "Photron high-speed cameras use proprietary custom CMOS",
                )
            else:
                still.append(model)
                continue
        else:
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
