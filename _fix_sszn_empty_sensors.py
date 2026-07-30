"""Fill 深视智能 remaining empty sensors from official product pages.

AIR-501: official stackBSI process, 2560x2048 @5.5um @1000fps high-speed
Solis B0555 / PRO: scientific BSI sCMOS, 2560x2048 @5.5um @240fps,
  PRO claims exclusive custom BSI + ultra-low noise (0.29e-); QE~95%
No public third-party part number disclosed — use descriptive official tags
(not bare '定制' which is treated as empty).
"""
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
    / "sszn_cameras.json"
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

RULES = [
    (
        r"^AIR-501",
        "Stacked BSI CMOS",
        "SSZN",
        "high",
        "官网 AIR-501: stackBSI工艺 2560x2048 5.5um 1000fps 高速; 未披露第三方料号",
    ),
    (
        r"^Solis B0555 PRO",
        "BSI sCMOS",
        "SSZN",
        "high",
        "官网 Solis B0555 PRO: 独家定制高性能 BSI 图像传感器; 2560x2048 5.5um 240fps; "
        "读出噪声 0.29e-; QE~95%@520nm",
    ),
    (
        r"^Solis B0555",
        "BSI sCMOS",
        "SSZN",
        "high",
        "官网 Solis B0555: 科研 sCMOS BSI 2560x2048 5.5um 240fps 0.6e-; 未披露具体 GSENSE 料号",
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
    still = []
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
    fields = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with PATH.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[done] filled={filled} still={still} by={by}")


if __name__ == "__main__":
    main()
