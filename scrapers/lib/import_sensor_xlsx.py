"""
Import Desktop/Sensor.xlsx into unified chip library.

Outputs:
  scrapers/storage/clean/sensor_library.json
  scrapers/storage/clean/sensor_library.csv

Optionally merges reverse camera usage from basler_sensors.json (or any *sensors*.json).

Usage:
  python -m scrapers.lib.import_sensor_xlsx
  python -m scrapers.lib.import_sensor_xlsx --xlsx "C:\\Users\\22082\\Desktop\\Sensor.xlsx"
  python -m scrapers.lib.import_sensor_xlsx --merge-cameras
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_shutter,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"
DEFAULT_XLSX = Path(r"C:\Users\22082\Desktop\Sensor.xlsx")

# Sheet name → chip vendor (as written in the workbook)
SHEET_VENDOR = {
    "KAI": "onsemi/KAI",
    "CMOSIS": "ams/CMOSIS",
    "安森美": "onsemi",
    "GPIXEL": "Gpixel",
    "SONY": "Sony",
    "DALSA": "Teledyne DALSA",
    "E2V": "Teledyne e2v",
    "ALEXIMA": "Alexima",
    "Sharp": "Sharp",
    "Cannon": "Canon",  # typo in source file
    "CANON": "Canon",
}

# Excel often turns 1/3 into float or date
FRACTION_OPTICS = {
    0.25: '1/4"',
    0.333333333333333: '1/3"',
    1 / 3: '1/3"',
    0.5: '1/2"',
    0.666666666666667: '2/3"',
    2 / 3: '2/3"',
    1.0: '1"',
    1: '1"',
}


def fix_optical_format(value: Any) -> str | None:
    if value is None or value == "":
        return None
    # Excel date mistake: user typed 4/3 and Excel stored as Apr 3 (any year)
    if isinstance(value, datetime):
        m, d = value.month, value.day
        # industrial optical fractions: 1/2, 1/3, 2/3, 4/3, 1/1 …
        if m <= 4 and d <= 4:
            return f'{m}/{d}"'
        return f"DATE_CORRUPT:{value.date().isoformat()}"
    if isinstance(value, float):
        # match known fractions with tolerance
        for k, label in FRACTION_OPTICS.items():
            if abs(float(value) - float(k)) < 1e-9:
                return label
        # 1.1, 2.3 etc. as inch diagonal shorthand
        if value == int(value) and value in (1, 2, 4):
            return f'{int(value)}"'
        return str(value)
    if isinstance(value, int):
        if value in FRACTION_OPTICS:
            return FRACTION_OPTICS[value]
        return f'{value}"' if value <= 4 else str(value)

    s = str(value).strip()
    if not s:
        return None
    # normalize quotes
    s = s.replace("″", '"').replace("”", '"')
    if re.fullmatch(r"\d+(\.\d+)?", s):
        # bare number like 1.1 or 35mm-ish
        if float(s) <= 4:
            return f'{s}"'
    return s


def fix_shutter(value: Any) -> str | None:
    if value is None or value == "":
        return None
    s = str(value).strip()
    # sheet uses G / R / R/G / sCMOS note in wrong column sometimes
    if s.upper() in {"G", "GS"}:
        return "Global"
    if s.upper() in {"R", "RS"}:
        return "Rolling"
    if "R/G" in s.upper() or "G/R" in s.upper():
        return "Global & Rolling"
    if s.upper() == "SCMOS":
        return None  # technology, not shutter
    return normalize_shutter(s)


def fix_color(value: Any) -> str | None:
    if value is None or value == "":
        return None
    s = str(value).strip()
    if s.upper() == "ALL":
        return "Both"  # mono+color variants exist
    if s in {"黑白", "Mono", "MONO"}:
        return "Mono"
    if s in {"彩色", "Color", "COLOR"}:
        return "Color"
    return normalize_color(s)


def parse_res(value: Any) -> tuple[int | None, int | None, str | None]:
    if value is None:
        return None, None, None
    s = str(value).strip().replace("*", "x").replace("×", "x")
    return parse_resolution_hv(s)


def parse_pixel(value: Any) -> float | None:
    if value is None:
        return None
    s = str(value).replace("µ", "u").replace("μ", "u")
    # 7.4*7.4um / 6um*6um
    m = re.search(r"([\d.]+)\s*[x*×]", s, re.I)
    if m:
        return float(m.group(1))
    return parse_pixel_um(s)


def read_xlsx(path: Path) -> list[dict[str, Any]]:
    wb = load_workbook(path, data_only=True, read_only=True)
    rows: list[dict[str, Any]] = []
    scraped_at = date.today().isoformat()

    for sheet_name in wb.sheetnames:
        vendor = SHEET_VENDOR.get(sheet_name, sheet_name)
        ws = wb[sheet_name]
        header = None
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            cells = list(row)
            if i == 0:
                header = [str(c).strip() if c is not None else "" for c in cells]
                continue
            if not cells or cells[0] is None or str(cells[0]).strip() == "":
                continue

            # map by header names when present
            def col(name_candidates: list[str], default_idx: int | None = None) -> Any:
                if header:
                    for name in name_candidates:
                        if name in header:
                            idx = header.index(name)
                            return cells[idx] if idx < len(cells) else None
                if default_idx is not None and default_idx < len(cells):
                    return cells[default_idx]
                return None

            sensor = str(col(["传感器", "sensor", "Sensor"], 0)).strip()
            res_raw = col(["分辨率", "resolution"], 1)
            pix_raw = col(["像元大小", "pixel", "像元"], 2)
            optic_raw = col(["光学接口", "光学尺寸", "optical"], 3)
            shut_raw = col(["曝光模式", "快门", "shutter"], 4)
            color_raw = col(["颜色", "color"], 5)

            # GPIXEL sometimes put sCMOS in shutter-like col (index 4)
            tech = None
            if shut_raw and str(shut_raw).strip().upper() == "SCMOS":
                tech = "sCMOS"
                shut_raw = None
            # CMOSIS col4 'G' is shutter
            res_w, res_h, res_text = parse_res(res_raw)
            pixel_um = parse_pixel(pix_raw)
            optical = fix_optical_format(optic_raw)
            shutter = fix_shutter(shut_raw)
            color = fix_color(color_raw)

            # DALSA sheet uses short names like 4M/5M — keep as-is, mark
            note_parts = []
            if optical and str(optical).startswith("DATE_CORRUPT"):
                note_parts.append("optical_format needs manual fix")
            if sheet_name == "DALSA" and re.fullmatch(r"[\d.]+M", sensor, re.I):
                note_parts.append("DALSA resolution-class name, not silicon PN")

            rows.append(
                {
                    "sensor": sensor,
                    "sensor_key": sensor.upper().replace(" ", ""),
                    "chip_vendor": vendor,
                    "chip_vendor_guess": guess_sensor_vendor(sensor),
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel_um,
                    "optical_format": optical,
                    "shutter": shutter,
                    "color": color,
                    "technology": tech,
                    "mp": round(res_w * res_h / 1_000_000, 2)
                    if res_w and res_h
                    else None,
                    "sheet": sheet_name,
                    "source": f"Sensor.xlsx#{sheet_name}",
                    "status": "from_xlsx",
                    "scraped_at": scraped_at,
                    "remark": "; ".join(note_parts) if note_parts else None,
                    "camera_count": 0,
                    "camera_brands": "",
                    "camera_models": "",
                    "cameras": [],
                }
            )
    wb.close()
    return rows


def merge_camera_usage(sensors: list[dict[str, Any]], clean_dir: Path) -> list[dict[str, Any]]:
    """Attach reverse camera lists from basler_sensors.json etc."""
    cam_files = list(clean_dir.glob("*_sensors.json"))
    # skip the library itself if re-run
    cam_files = [p for p in cam_files if p.name != "sensor_library.json"]
    if not cam_files:
        print("[merge] no *_sensors.json found, skip camera usage")
        return sensors

    usage: dict[str, dict[str, Any]] = {}
    for p in cam_files:
        data = json.loads(p.read_text(encoding="utf-8"))
        print(f"[merge] load {p.name}: {len(data)} chips")
        for row in data:
            key = (row.get("sensor") or "").upper().replace(" ", "")
            if not key:
                continue
            if key not in usage:
                usage[key] = {
                    "camera_count": 0,
                    "brands": set(),
                    "models": [],
                    "cameras": [],
                    "optical_format": row.get("optical_format"),
                    "pixel_um": row.get("pixel_um"),
                    "res_w": row.get("res_w"),
                    "res_h": row.get("res_h"),
                    "res_text": row.get("res_text"),
                }
            u = usage[key]
            u["camera_count"] += int(row.get("camera_count") or 0)
            for b in (row.get("brands") or "").split(";"):
                b = b.strip()
                if b:
                    u["brands"].add(b)
            cams = row.get("cameras") or []
            u["cameras"].extend(cams)
            for fld in ("optical_format", "pixel_um", "res_w", "res_h", "res_text"):
                if u.get(fld) in (None, "") and row.get(fld) not in (None, ""):
                    u[fld] = row.get(fld)

    by_key = {r["sensor_key"]: r for r in sensors}
    extra_from_cameras = 0

    for key, u in usage.items():
        if key in by_key:
            r = by_key[key]
            r["camera_count"] = u["camera_count"]
            r["camera_brands"] = "; ".join(sorted(u["brands"]))
            r["cameras"] = u["cameras"]
            r["camera_models"] = "; ".join(
                f"{c.get('brand')}:{c.get('model')}" for c in u["cameras"]
            )
            # fill missing specs from camera scrape if xlsx empty
            for fld in ("optical_format", "pixel_um", "res_w", "res_h", "res_text"):
                if r.get(fld) in (None, "") or (
                    isinstance(r.get(fld), str) and r[fld].startswith("DATE_CORRUPT")
                ):
                    if u.get(fld) not in (None, ""):
                        r[fld] = u[fld]
            if r["camera_count"]:
                r["status"] = "xlsx+cameras"
        else:
            # chip seen on cameras but not in Sensor.xlsx
            extra_from_cameras += 1
            display_name = key
            for p in cam_files:
                data = json.loads(p.read_text(encoding="utf-8"))
                for row in data:
                    if (row.get("sensor") or "").upper().replace(" ", "") == key:
                        display_name = row["sensor"]
                        break
            sensors.append(
                {
                    "sensor": display_name,
                    "sensor_key": key,
                    "chip_vendor": guess_sensor_vendor(display_name) or "Unknown",
                    "chip_vendor_guess": guess_sensor_vendor(display_name),
                    "res_w": u.get("res_w"),
                    "res_h": u.get("res_h"),
                    "res_text": u.get("res_text"),
                    "pixel_um": u.get("pixel_um"),
                    "optical_format": u.get("optical_format"),
                    "shutter": None,
                    "color": None,
                    "technology": None,
                    "mp": None,
                    "sheet": None,
                    "source": "from_camera_scrape_only",
                    "status": "cameras_only",
                    "scraped_at": date.today().isoformat(),
                    "remark": "not in Sensor.xlsx; from camera reverse index",
                    "camera_count": u["camera_count"],
                    "camera_brands": "; ".join(sorted(u["brands"])),
                    "camera_models": "; ".join(
                        f"{c.get('brand')}:{c.get('model')}" for c in u["cameras"]
                    ),
                    "cameras": u["cameras"],
                }
            )

    print(f"[merge] cameras_only chips added: {extra_from_cameras}")
    return sensors


def dedupe(sensors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer richer row when same sensor appears twice."""
    best: dict[str, dict[str, Any]] = {}
    for r in sensors:
        key = r["sensor_key"]
        if key not in best:
            best[key] = r
            continue
        old = best[key]
        # prefer xlsx specs + higher camera_count
        score = lambda x: (
            0 if x.get("source", "").startswith("from_camera") else 1,
            x.get("camera_count") or 0,
            1 if x.get("pixel_um") else 0,
            1 if x.get("res_w") else 0,
        )
        if score(r) > score(old):
            # keep cameras from the other if richer
            if (old.get("camera_count") or 0) > (r.get("camera_count") or 0):
                r["camera_count"] = old["camera_count"]
                r["cameras"] = old.get("cameras") or r.get("cameras")
                r["camera_models"] = old.get("camera_models") or r.get("camera_models")
                r["camera_brands"] = old.get("camera_brands") or r.get("camera_brands")
            best[key] = r
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN.mkdir(parents=True, exist_ok=True)
    rows = sorted(
        rows,
        key=lambda r: (
            r.get("chip_vendor") or "",
            r.get("sensor") or "",
        ),
    )
    json_path = CLEAN / "sensor_library.json"
    csv_path = CLEAN / "sensor_library.csv"
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    fields = [
        "sensor",
        "chip_vendor",
        "chip_vendor_guess",
        "res_w",
        "res_h",
        "res_text",
        "pixel_um",
        "optical_format",
        "shutter",
        "color",
        "technology",
        "mp",
        "camera_count",
        "camera_brands",
        "camera_models",
        "sheet",
        "source",
        "status",
        "scraped_at",
        "remark",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    print(f"[out] {json_path} ({len(rows)} sensors)")
    print(f"[out] {csv_path}")

    by_vendor: dict[str, int] = {}
    for r in rows:
        v = r.get("chip_vendor") or "?"
        by_vendor[v] = by_vendor.get(v, 0) + 1
    print("[summary] by vendor:", dict(sorted(by_vendor.items(), key=lambda x: -x[1])))
    with_cam = sum(1 for r in rows if (r.get("camera_count") or 0) > 0)
    corrupt = sum(
        1
        for r in rows
        if isinstance(r.get("optical_format"), str)
        and r["optical_format"].startswith("DATE_CORRUPT")
    )
    print(f"[summary] with camera usage: {with_cam}/{len(rows)}")
    print(f"[summary] optical_format DATE_CORRUPT: {corrupt}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Import Sensor.xlsx chip library")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    ap.add_argument(
        "--merge-cameras",
        action="store_true",
        default=True,
        help="merge reverse camera usage (default on)",
    )
    ap.add_argument(
        "--no-merge-cameras",
        action="store_true",
        help="do not merge basler_sensors etc.",
    )
    args = ap.parse_args()
    if not args.xlsx.exists():
        print(f"File not found: {args.xlsx}")
        sys.exit(1)

    print(f"[in] {args.xlsx}")
    sensors = read_xlsx(args.xlsx)
    print(f"[xlsx] {len(sensors)} rows")

    if not args.no_merge_cameras and args.merge_cameras:
        sensors = merge_camera_usage(sensors, CLEAN)

    sensors = dedupe(sensors)
    write_outputs(sensors)

    # also copy a snapshot of source into project data/
    data_dir = _ROOT.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    try:
        import shutil

        dest = data_dir / "Sensor.xlsx"
        shutil.copy2(args.xlsx, dest)
        print(f"[copy] {dest}")
    except Exception as e:
        print(f"[copy] skip: {e}")


if __name__ == "__main__":
    main()
