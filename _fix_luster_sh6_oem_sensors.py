"""Align 凌云光 SH6/SH3 high-speed sensors with 深视 SH platform (OEM rebrand).

Evidence: identical model names + full-frame res/fps/pixel/ISO/memory/housing
copy; Luster pages do not disclose third-party part numbers ('特殊定制传感器').
IMX265 (3.45um 2048x1536 industrial) is physically inconsistent with
2048x1024@9um@6600fps.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "luster_cameras.json"
)

# model prefix/exact -> (sensor, vendor, conf, note)
FIXES = {
    "SH6-207": (
        "GSPRINT4510",
        "Gpixel",
        "high",
        "OEM/同平台深视 SH6-207: 2048x1024@9um@6600fps => GSPRINT4510; "
        "was IMX265 (inconsistent 3.45um industrial Pregius)",
    ),
    "SH6-802": (
        "GSPRINT4521",
        "Gpixel",
        "high",
        "OEM/同平台深视 SH6-802: 4096x2048@4.5um@2000fps => GSPRINT4521 (half-height/ROI of 21MP); "
        "was IMX304 (3.45um, wrong pitch/speed class)",
    ),
}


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
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        model = (r.get("model") or "").strip()
        hit = None
        for key, val in FIXES.items():
            if model == key or model.startswith(key):
                hit = val
                break
        if not hit:
            continue
        sensor, vendor, conf, note = hit
        old = r.get("sensor")
        if old == sensor:
            print(f"  {model}: already {sensor}")
            continue
        r["sensor"] = sensor
        r["sensor_manufacturer"] = vendor
        r["chip_vendor_guess"] = vendor
        r["sensor_confidence"] = conf
        r["sensor_source"] = note
        r["sensor_note"] = (
            f"likely 深视 OEM rebrand (same SH6 model/specs); sensor aligned to SSZN"
        )
        prev = r.get("remark") or ""
        tag = f"sensor_fix: {old!r} -> {sensor}; {note}"
        if "sensor_fix" not in prev or sensor not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        print(f"  {model}: {old!r} -> {sensor}")

    PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(PATH, rows)
    print(f"[done] fixed={n}")


if __name__ == "__main__":
    main()
