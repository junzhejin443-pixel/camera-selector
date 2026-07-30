"""
Reverse index: cameras → unique chip/sensor list.

Input: one or more clean camera JSON arrays (unified schema).
Output:
  - sensors.json / sensors.csv  (chip as primary entity)
  - each chip lists cameras that use it

Usage:
  python -m scrapers.lib.build_chip_index
  python -m scrapers.lib.build_chip_index --inputs scrapers/storage/clean/basler_cameras.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"


def load_cameras(paths: list[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"expected list in {p}")
        rows.extend(data)
        print(f"[in] {p.name}: {len(data)} cameras")
    return rows


def build_index(cameras: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}

    for cam in cameras:
        sensor = (cam.get("sensor") or "").strip()
        if not sensor:
            continue
        key = sensor.upper()
        if key not in buckets:
            buckets[key] = {
                "sensor": sensor,
                "sensor_key": key,
                "chip_vendor_guess": guess_sensor_vendor(sensor),
                "optical_format": cam.get("optical_format"),
                "pixel_um": cam.get("pixel_um"),
                "res_w": cam.get("res_w"),
                "res_h": cam.get("res_h"),
                "res_text": cam.get("res_text"),
                "shutter_seen": set(),
                "color_seen": set(),
                "mp_seen": set(),
                "brands": set(),
                "series_seen": set(),
                "camera_count": 0,
                "cameras": [],  # list of {brand, model, series, interface, fps, url}
                "sources": set(),
            }
        b = buckets[key]
        b["camera_count"] += 1
        brand = cam.get("brand") or "?"
        b["brands"].add(brand)
        if cam.get("series"):
            b["series_seen"].add(cam["series"])
        if cam.get("shutter"):
            b["shutter_seen"].add(cam["shutter"])
        if cam.get("color"):
            b["color_seen"].add(cam["color"])
        if cam.get("mp") is not None:
            b["mp_seen"].add(cam["mp"])
        # fill missing geometry from any camera that has it
        for fld in ("optical_format", "pixel_um", "res_w", "res_h", "res_text"):
            if b.get(fld) in (None, "") and cam.get(fld) not in (None, ""):
                b[fld] = cam.get(fld)
        if cam.get("source"):
            b["sources"].add(cam["source"])
        b["cameras"].append(
            {
                "brand": brand,
                "model": cam.get("model"),
                "series": cam.get("series"),
                "interface": cam.get("interface"),
                "fps": cam.get("fps"),
                "color": cam.get("color"),
                "mp": cam.get("mp"),
                "url": cam.get("url"),
            }
        )

    rows: list[dict[str, Any]] = []
    for key in sorted(buckets.keys()):
        b = buckets[key]
        cams = sorted(b["cameras"], key=lambda x: (x.get("brand") or "", x.get("model") or ""))
        # compact model list for CSV
        model_list = [f"{c['brand']}:{c['model']}" for c in cams]
        rows.append(
            {
                "sensor": b["sensor"],
                "chip_vendor_guess": b["chip_vendor_guess"],
                "optical_format": b["optical_format"],
                "pixel_um": b["pixel_um"],
                "res_w": b["res_w"],
                "res_h": b["res_h"],
                "res_text": b["res_text"],
                "shutter_variants": "; ".join(sorted(b["shutter_seen"])),
                "color_variants": "; ".join(sorted(b["color_seen"])),
                "mp_variants": "; ".join(str(x) for x in sorted(b["mp_seen"])),
                "camera_count": b["camera_count"],
                "brands": "; ".join(sorted(b["brands"])),
                "series": "; ".join(sorted(b["series_seen"])),
                "camera_models": "; ".join(model_list),
                "sources": "; ".join(sorted(b["sources"])),
                "cameras": cams,  # full detail for JSON
            }
        )
    rows.sort(key=lambda r: (-r["camera_count"], r["sensor"]))
    return rows


def write_outputs(rows: list[dict[str, Any]], prefix: str = "sensors_from_cameras") -> None:
    CLEAN.mkdir(parents=True, exist_ok=True)
    json_path = CLEAN / f"{prefix}.json"
    csv_path = CLEAN / f"{prefix}.csv"

    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    flat_fields = [
        "sensor",
        "chip_vendor_guess",
        "optical_format",
        "pixel_um",
        "res_w",
        "res_h",
        "res_text",
        "shutter_variants",
        "color_variants",
        "mp_variants",
        "camera_count",
        "brands",
        "series",
        "camera_models",
        "sources",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=flat_fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    print(f"[out] {json_path} ({len(rows)} chips)")
    print(f"[out] {csv_path}")
    vendor_count: dict[str, int] = defaultdict(int)
    for r in rows:
        vendor_count[r["chip_vendor_guess"] or "?"] += 1
    print("[summary] by guessed vendor:", dict(sorted(vendor_count.items(), key=lambda x: -x[1])))
    if rows:
        print("[summary] top chips:")
        for r in rows[:8]:
            print(f"  {r['sensor']:16} cams={r['camera_count']:3} vendor={r['chip_vendor_guess']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build reverse chip index from camera JSONs")
    ap.add_argument(
        "--inputs",
        nargs="*",
        default=None,
        help="camera json files (default: all *_cameras.json in clean/)",
    )
    ap.add_argument("--prefix", default="sensors_from_cameras")
    args = ap.parse_args()

    if args.inputs:
        paths = [Path(p) for p in args.inputs]
    else:
        paths = sorted(CLEAN.glob("*_cameras.json"))
    if not paths:
        print("No camera JSON found. Run a brand adapter first.")
        sys.exit(1)

    cameras = load_cameras(paths)
    rows = build_index(cameras)
    write_outputs(rows, prefix=args.prefix)


if __name__ == "__main__":
    main()
