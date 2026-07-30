"""Label ToupTek SWIR334/335/336 CQD sensors as 中芯热成 (Qdot Tech)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "touptek_cameras.json"

# Colloidal quantum-dot SWIR FPAs used on ToupTek 334/335/336 series
# Vendor: 中芯热成科技(北京)有限责任公司 (infrared quantum-dot imaging chips)
SENSOR = "中芯热成-CQD-15um"
VENDOR = "中芯热成"


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = (r.get("model") or "").upper()
        old = r.get("sensor") or ""
        is_cqd = (
            old in ("CN-CQD-15um", SENSOR)
            or m.startswith("SWIR334")
            or m.startswith("SWIR335")
            or m.startswith("SWIR336")
        )
        if not is_cqd:
            continue
        r["sensor"] = SENSOR
        r["sensor_raw"] = SENSOR
        r["chip_vendor_guess"] = VENDOR
        r["sensor_confidence"] = "high"
        r["sensor_source"] = "touptek_cqd_series_zhongxin_recheng"
        r["_sensor_source"] = r["sensor_source"]
        if not r.get("pixel_um"):
            r["pixel_um"] = 15.0
        if not r.get("shutter"):
            r["shutter"] = "Global"
        prev = r.get("remark") or ""
        note = (
            f"sensor_fix: {old} -> {SENSOR}; "
            "CQD quantum-dot SWIR FPA vendor 中芯热成科技(北京)"
        )
        if "中芯热成" not in prev:
            r["remark"] = f"{prev} | {note}".strip(" |")
        n += 1
        print(f"{r.get('model')}: {old} -> {SENSOR} vendor={VENDOR}")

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
    print(f"[done] n={n} wrote {PATH}")


if __name__ == "__main__":
    main()
