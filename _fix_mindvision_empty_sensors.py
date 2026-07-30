"""Fill MindVision (迈德威视) cameras missing sensor."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATHS = [
    CLEAN / "mindvision_cameras.json",
    CLEAN / "mindvision_linescan_cameras.json",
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

# prefix -> sensor, vendor, conf, note, optional (res_w, res_h)
RULES: list[tuple[str, str, str, str, str, tuple[int, int] | None]] = [
    (
        r"^MV-GE40",
        "IMX287",
        "Sony",
        "high",
        "720x540 6.9um 1/2.9\" GS = Sony IMX287 exact; 官网仅写 CMOS",
        None,
    ),
    (
        r"^MV-SUA40",
        "IMX287",
        "Sony",
        "high",
        "720x540 6.9um 1/2.9\" GS = Sony IMX287 exact (USB3 同芯)",
        None,
    ),
    (
        r"^MV-GE508",
        "IMX183",
        "Sony",
        "medium_high",
        "2744x1836@4.8um 1\" ≈ IMX183 2x2 bin (5496x3672@2.4); 低帧/预装950nm 吻合卷帘 NIR",
        None,
    ),
    (
        r"^MV-H2FL84",
        "GLT5008BSI",
        "Gpixel",
        "high",
        "Gpixel GLT5008BSI 8208x256 5um TDI exact; 光学 41.04x1.28mm 吻合",
        (8208, 256),
    ),
    (
        r"^MV-PXL90M",
        "GLT5009BSI",
        "Gpixel",
        "high",
        "官网 CMOS-TDI 9072x(256+32) 5um = Gpixel GLT5009BSI exact",
        (9072, 288),
    ),
    (
        r"^MV-XGC6400",
        "MindVision",
        "MindVision",
        "high",
        "官网规格表 传感器型号=MindVision；4/3\" 8192x8192 1.8um GS 自有/定制芯代号",
        (8192, 8192),
    ),
]


def is_empty(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return (not t) or t.lower() in PLACEHOLDERS


def match(model: str):
    for pat, sensor, vendor, conf, note, res in RULES:
        if re.match(pat, model, re.I):
            return sensor, vendor, conf, note, res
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
        sensor, vendor, conf, note, res = hit
        old = r.get("sensor")
        r["sensor"] = sensor
        r["sensor_manufacturer"] = vendor
        r["chip_vendor_guess"] = vendor
        r["sensor_confidence"] = conf
        r["sensor_source"] = note
        if res and (not r.get("res_w") or not r.get("res_h")):
            r["res_w"], r["res_h"] = res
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
