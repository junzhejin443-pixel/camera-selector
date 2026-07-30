"""Fill I-TEK (埃科) cameras missing sensor from official/res match + confirmations."""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATHS = [
    CLEAN / "itek_cameras.json",
    CLEAN / "itek_linescan_cameras.json",
]
CURATED = Path(__file__).resolve().parent / "scrapers" / "storage" / "curated_sensors.json"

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

# prefix match (longest first). Values: sensor, vendor, conf, note, optional pixel_um fix
RULES: list[tuple[str, str, str, str, str, float | None]] = [
    # high-res / confirmed
    (
        "TTS246MNCXP",
        "LI8020SA",
        "Canon",
        "high",
        "Canon LI8020SA 250MP 1.5um (19568x12588 class); res/pitch match",
        None,
    ),
    (
        "TTS245MSCXP",
        "IMX811",
        "Sony",
        "high",
        "Sony IMX811 245.7MP 2.81um 19200x12800 exact library match",
        None,
    ),
    (
        "TTS152MPCXP",
        "GMAX32152",
        "Gpixel",
        "high",
        "Gpixel GMAX32152 152MP 3.2um 16544x9200 exact",
        None,
    ),
    (
        "TTS120MCL",
        "120MXS",
        "Canon",
        "high",
        "Canon 120MXS 120MP 2.2um (13280x9184 class); prior confirmed",
        None,
    ),
    (
        "TS25MCXP-85",
        "PYTHON25K",
        "onsemi",
        "high",
        "onsemi PYTHON 25K / VITA-25K 5120x5120 4.5um APS-H exact",
        None,
    ),
    (
        "TS21MCXP12",
        "GSPRINT4521",
        "Gpixel",
        "high",
        "Gpixel GSPRINT4521 21MP 5120x4096 4.5um exact",
        None,
    ),
    (
        "HS21MCXP12",
        "GSPRINT4521",
        "Gpixel",
        "high",
        "Gpixel GSPRINT4521 21MP 5120x4096 4.5um exact (HS 高速同芯)",
        None,
    ),
    (
        "TS12MCXP",
        "CMV12000",
        "ams/CMOSIS",
        "high",
        "ams CMV12000 4096x3072 5.5um; peer TS12MCXP10-305 already CMV12000",
        None,
    ),
    (
        "TS12MCL",
        "CMV12000",
        "ams/CMOSIS",
        "high",
        "ams CMV12000 4096x3072 5.5um exact",
        None,
    ),
    (
        "HS12MCXP12",
        "CMV12000",
        "ams/CMOSIS",
        "high",
        "埃科官网 4096x3080 5.6um GS ≈ CMV12000 类; 同步修正 pixel_um=5.6",
        5.6,
    ),
    (
        "HS12MCXP",
        "CMV12000",
        "ams/CMOSIS",
        "high",
        "埃科官网 4096x3080 5.6um GS ≈ CMV12000 类; 同步修正 pixel_um=5.6",
        5.6,
    ),
    (
        "TS10MSFP",
        "GSPRINT4510",
        "Gpixel",
        "high",
        "Gpixel GSPRINT4510 4608x2176 4.5um 366fps; prior confirmed",
        None,
    ),
    (
        "TS5M3CXP",
        "PYTHON5000",
        "onsemi",
        "high",
        "onsemi PYTHON5000 2592x2048 4.8um exact",
        None,
    ),
    (
        "TS5MCL",
        "Lince5M",
        "Teledyne e2v",
        "high",
        "e2v Lince5M 2560x2048 5.0um exact library match",
        None,
    ),
    (
        "UB12M3EAU30",
        "GMAX3412",
        "Gpixel",
        "high",
        "Gpixel GMAX3412 4096x3072 3.4um; peer UB12M3ED already GMAX3412",
        None,
    ),
    (
        "UA1M5AB",
        "IMX273",
        "Sony",
        "high",
        "Sony IMX273 1440x1080 3.45um GS; peer UA1M5ABU30-249 = IMX273",
        None,
    ),
    (
        "UA2M2ARGV-9M-940LP",
        "IMX183",
        "Sony",
        "medium_high",
        "官方卷帘 1832x1224@7.2um = IMX183 3x3 bin (5496x3672@2.4); 光学尺寸 15.98mm 吻合",
        None,
    ),
    (
        "TPL512",
        "InGaAs",
        "Unknown",
        "high",
        "埃科官网: 全局快门 InGaAs 短波红外 512x2 25um 950-1700nm",
        None,
    ),
]


def is_empty(s) -> bool:
    if s is None:
        return True
    t = str(s).strip()
    return (not t) or t.lower() in PLACEHOLDERS


def match(model: str):
    for prefix, sensor, vendor, conf, note, px in sorted(
        RULES, key=lambda x: -len(x[0])
    ):
        if model.startswith(prefix) or model == prefix:
            return sensor, vendor, conf, note, px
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


def process(path: Path, curated: dict) -> tuple[int, list[str]]:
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
        sensor, vendor, conf, note, px_fix = hit
        old = r.get("sensor")
        r["sensor"] = sensor
        r["sensor_manufacturer"] = vendor
        r["chip_vendor_guess"] = vendor
        r["sensor_confidence"] = conf
        r["sensor_source"] = note
        if px_fix is not None:
            old_px = r.get("pixel_um")
            r["pixel_um"] = px_fix
            note = f"{note}; pixel_um {old_px} -> {px_fix}"
        prev = r.get("remark") or ""
        tag = f"sensor_fill: {old!r} -> {sensor}; {note}"
        if "sensor_fill" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        curated.setdefault("itek", {})[model] = {
            "sensor": sensor,
            "chip_vendor": vendor,
            "source": note,
            "confidence": conf,
        }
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
    curated = {}
    if CURATED.exists():
        curated = json.loads(CURATED.read_text(encoding="utf-8"))
    total = 0
    all_still: list[str] = []
    for p in PATHS:
        f, s = process(p, curated)
        total += f
        all_still.extend(s)
    CURATED.write_text(json.dumps(curated, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] total_filled={total} still_empty={all_still}")


if __name__ == "__main__":
    main()
