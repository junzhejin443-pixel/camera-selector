"""Fill Hikrobot cameras missing sensor using official product-table codes."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATHS = [
    CLEAN / "hikrobot_cameras.json",
    CLEAN / "hikrobot_linescan_cameras.json",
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

# Official Hikrobot product-list sensor model codes + notes
# SS / BSI / HK are the names Hikrobot publishes on CE/CS/CU/CH pages.
MODEL_MAP: dict[str, dict] = {
    # 1.3MP 1280x1024 4.0um global — product table: SS
    "HK-YX31Z-2WM(NPOE)": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CE/CS/CU 列表传感器型号 SS；1/2.7\" 4.0um Global",
    },
    "MV-CE013-80GC": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CE 列表传感器型号 SS",
    },
    "MV-CE013-80GM": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CE 列表传感器型号 SS",
    },
    "MV-CS013-80GC": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CS 列表传感器型号 SS",
    },
    "MV-CS013-80GM": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CS 列表传感器型号 SS",
    },
    "MV-CS013-80UC": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CS 列表传感器型号 SS",
    },
    "MV-CS013-80UM": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CS 列表传感器型号 SS",
    },
    "MV-CU013-80GC": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GC V2": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GC(NPOE)": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GC(NPOE) V2": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GM": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GM V2": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GM(NPOE)": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80GM(NPOE) V2": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80UC": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    "MV-CU013-80UM": {
        "sensor": "SS",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CU 列表传感器型号 SS",
    },
    # 6MP 3200x1944 2.0um rolling — product table: BSI
    "MV-CU060-60GC": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI；卷帘 2.0um 1/2.4\"",
    },
    "MV-CU060-60GC V2": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI",
    },
    "MV-CU060-60GC(NPOE)": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI",
    },
    "MV-CU060-60GC(NPOE) V2": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI",
    },
    "MV-CU060-60GM": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI；卷帘 2.0um 1/2.4\"",
    },
    "MV-CU060-60GM V2": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI",
    },
    "MV-CU060-60GM(NPOE)": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI",
    },
    "MV-CU060-60GM(NPOE) V2": {
        "sensor": "BSI",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网/规格书传感器型号 BSI",
    },
    # 16MP 4000x4000 3.2um global — product table: HK
    "MV-CH160-60GM": {
        "sensor": "HK",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "note": "海康官网 CH 列表传感器型号 HK；1.1\" 3.2um Global 4000x4000",
    },
    # LWIR 640x512 17um — VOx uncooled (not InGaAs)
    "MV-CI003-GL-N6": {
        "sensor": "VOx",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "sensor_type": "LWIR",
        "note": "海康官网/规格：氧化钒非制冷探测器(VOx) 长波红外 8-14um",
    },
    "MV-CI003-GL-N15": {
        "sensor": "VOx",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "sensor_type": "LWIR",
        "note": "海康官网/规格：氧化钒非制冷探测器(VOx) 长波红外",
    },
    "MV-CI003-GL-N25": {
        "sensor": "VOx",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "sensor_type": "LWIR",
        "note": "海康官网/规格：氧化钒非制冷探测器(VOx) 长波红外",
    },
    "MV-CI003-GL-N35": {
        "sensor": "VOx",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "sensor_type": "LWIR",
        "note": "海康官网/规格：氧化钒非制冷探测器(VOx) 长波红外",
    },
    "MV-CI003-GL-T6": {
        "sensor": "VOx",
        "sensor_manufacturer": "Hikrobot",
        "chip_vendor_guess": "Hikrobot",
        "sensor_type": "LWIR",
        "note": "海康官网/规格：氧化钒非制冷测温型(VOx) 长波红外",
    },
}


def is_empty(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return (not t) or t.lower() in PLACEHOLDERS


def apply_fill(row: dict, info: dict) -> None:
    old = row.get("sensor")
    row["sensor"] = info["sensor"]
    if info.get("sensor_manufacturer"):
        row["sensor_manufacturer"] = info["sensor_manufacturer"]
    if info.get("chip_vendor_guess"):
        row["chip_vendor_guess"] = info["chip_vendor_guess"]
    if info.get("sensor_type") and not row.get("sensor_type"):
        row["sensor_type"] = info["sensor_type"]
    row["sensor_confidence"] = "official_product_table"
    row["sensor_source"] = "hikrobotics product list / datasheet"
    prev = row.get("remark") or ""
    note = info.get("note") or ""
    tag = f"sensor_fill: {old!r} -> {info['sensor']}; {note}"
    if "sensor_fill" not in prev:
        row["remark"] = f"{prev} | {tag}".strip(" |")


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
        info = MODEL_MAP.get(model)
        # pattern fallback for CU060-60 / CU013-80 / CI003 variants
        if info is None:
            m = model
            if re.match(r"MV-CU013-80", m):
                info = MODEL_MAP["MV-CU013-80GM"]
            elif re.match(r"MV-CU060-60", m):
                info = MODEL_MAP["MV-CU060-60GM"]
            elif re.match(r"MV-CI003-GL-", m):
                info = MODEL_MAP["MV-CI003-GL-N6"]
            elif re.match(r"MV-CS013-80", m):
                info = MODEL_MAP["MV-CS013-80GM"]
            elif re.match(r"MV-CE013-80", m):
                info = MODEL_MAP["MV-CE013-80GM"]

        if info is None:
            still.append(model)
            continue
        apply_fill(r, info)
        filled += 1
        by[info["sensor"]] = by.get(info["sensor"], 0) + 1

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
