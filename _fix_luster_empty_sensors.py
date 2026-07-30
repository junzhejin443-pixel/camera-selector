"""Fill 凌云光 (Luster) cameras missing sensor from official product pages."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATHS = [CLEAN / "luster_cameras.json"]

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

# prefix -> sensor, vendor, conf, note
RULES: list[tuple[str, str, str, str, str]] = [
    (
        r"^LBAS-GE04S-313",
        "IMX287",
        "Sony",
        "high",
        "720x540 6.9um GS 313fps = Sony IMX287; peer LBAS-U304S-526=IMX287",
    ),
    (
        r"^CB1000-GE512",
        "InGaAs",
        "Unknown",
        "high",
        "凌云光官网: 探测器材料/传感器类型=InGaAs; 512x1 25um 0.9-1.7um 线扫",
    ),
    (
        r"^CB2000-CG640-1000NS",
        "MCT",
        "Unknown",
        "high",
        "凌云光官网: 芯片材料=MCT (HgCdTe); 640x512 15um 1.0-2.5um 斯特林制冷扩展SWIR",
    ),
    (
        r"^CB2000-GE640-100ST",
        "InGaAs",
        "Unknown",
        "high",
        "凌云光官网: 芯片材料=InGaAs; 640x512 15um 0.4-1.7um 100fps",
    ),
    (
        r"^CB2000-CL5M-130VT",
        "IMX992",
        "Sony",
        "medium_high",
        "官网 探测器材料=InGaAs 2560x2048 3.45um 0.4-1.7um ≈ Sony SenSWIR IMX992 5.3MP 类",
    ),
    (
        r"^SH6-505",
        "Luster Custom CMOS",
        "Luster",
        "high",
        "官网未披露料号; 2560x2016 9um 4500fps 高速一体式; peer SH6-504=Custom CMOS",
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
        if any(x in sensor for x in ("InGaAs", "MCT")):
            r["sensor_type"] = r.get("sensor_type") or "SWIR"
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
