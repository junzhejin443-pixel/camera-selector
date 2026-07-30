"""Apply user-confirmed 埃科 area sensor tags + confidence."""
from __future__ import annotations

import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
ITEK = CLEAN / "itek_cameras.json"
CURATED = Path(__file__).resolve().parent / "scrapers" / "storage" / "curated_sensors.json"

# prefix -> (sensor, vendor, confidence, status_note)
# confidence: high=确认, medium_high=高概率, medium=待确认, low=需厂家/资料不足
RULES: list[tuple[str, str, str, str, str]] = [
    ("UA6M3ARGV", "IMX178", "Sony", "high", "✅确认 Sony IMX178"),
    ("UA6M3ARU30", "IMX178", "Sony", "high", "✅确认 Sony IMX178（同系列）"),
    ("UB16MAG2G5V", "IMX542", "Sony", "high", "✅确认 Sony IMX542"),
    ("UB20MAG2G5V", "IMX541", "Sony", "high", "✅确认 Sony IMX541"),
    ("UB24MAG", "IMX530", "Sony", "high", "✅确认 Sony IMX530"),
    ("TTS120MCL", "120MXS", "Canon", "high", "✅确认 Canon 120MXS"),
    ("TTS15M2CL", "KAI-16070", "onsemi", "high", "✅确认 KAI-16070"),
    ("TTS246MNCXP", "Custom CMOS", "Unknown", "low", "⚠️公开资料不足，Custom CMOS"),
    ("TS2M8S", "IMX421", "Sony", "medium", "⚠️待最终确认 IMX421"),
    ("TS8M9SGV", "IMX255", "Sony", "medium_high", "✅高概率 IMX255"),
    ("UB8M9AA", "IMX255", "Sony", "medium_high", "✅高概率 IMX255（同 8M 9um 系）"),
    ("UA8M3ASGV", "IMX585", "Sony", "medium_high", "✅高概率 IMX585"),
    ("UA2M3CAGV", "IMX136", "Sony", "medium", "⚠️待确认 IMX136"),
    ("UB2M4NACXP12", "CMV2000", "ams/CMOSIS", "medium", "⚠️需厂家确认 CMV2000"),
    ("TS10MSFP", "GSPRINT4510", "Gpixel", "high", "✅确认 GSPRINT4510"),
    ("UB1M3ERU30", "SCD Cardinal 1280", "SCD", "medium", "SCD Cardinal 1280（SWIR/InGaAs）"),
]


def match_rule(model: str) -> tuple[str, str, str, str] | None:
    for prefix, sensor, vendor, conf, note in RULES:
        if model.startswith(prefix):
            return sensor, vendor, conf, note
    return None


def main() -> None:
    cams = json.loads(ITEK.read_text(encoding="utf-8"))
    curated = json.loads(CURATED.read_text(encoding="utf-8"))
    itek = curated.setdefault("itek", {})

    n = 0
    for cam in cams:
        model = cam.get("model") or ""
        hit = match_rule(model)
        if not hit:
            continue
        sensor, vendor, conf, note = hit
        old = cam.get("sensor")
        cam["sensor"] = sensor
        cam["chip_vendor_guess"] = vendor
        cam["sensor_manufacturer"] = vendor
        cam["sensor_confidence"] = conf
        cam["sensor_source"] = note
        cam["_sensor_source"] = "user_confirmed_table"
        cam["remark"] = note
        itek[model] = {
            "sensor": sensor,
            "chip_vendor": vendor,
            "source": note,
            "confidence": conf,
        }
        n += 1
        print(f"{model}: {old} -> {sensor} [{conf}] {note}")

    ITEK.write_text(json.dumps(cams, ensure_ascii=False, indent=2), encoding="utf-8")
    CURATED.write_text(json.dumps(curated, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"updated={n}")


if __name__ == "__main__":
    main()
