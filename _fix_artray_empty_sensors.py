"""Fill ARTRAY cameras missing sensor from official product tables."""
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
    / "artray_cameras.json"
)
# also linescan if present
PATHS = [
    PATH,
    PATH.parent / "artray_linescan_cameras.json",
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

RULES: list[tuple[str, str, str, str, str]] = [
    (
        r"^ARTCAM-032MWIR",
        "InSb",
        "i3system",
        "high",
        "artray.co.jp/mwir: Sensor Type=InSb (Indium Antimonide) i3system; 640x512 15um 3-5um MWIR",
    ),
    (
        r"^ARTCAM-131TNIR",
        "InGaAs",
        "CLPT",
        "high",
        "artray.co.jp/tnir: CLPT Taiwan InGaAs 640x512 15um 900-1700nm (USB3; TEC variant same)",
    ),
    (
        r"^ARTCAM-800SN",
        "IMX179",
        "Sony",
        "medium_high",
        "artray.co.jp/uvc: Sensor Manufacturer=SONY 8MP 3264x2448 1.4um 1/3.2\" rolling ≈ IMX179",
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
        if sensor in ("InSb", "InGaAs"):
            r["sensor_type"] = r.get("sensor_type") or (
                "MWIR" if sensor == "InSb" else "SWIR"
            )
        prev = r.get("remark") or ""
        tag = f"sensor_fill: {old!r} -> {sensor}; {note}"
        if "sensor_fill" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        filled += 1
        by[sensor] = by.get(sensor, 0) + 1
        print(f"  {model}: {old!r} -> {sensor} [{conf}]")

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
