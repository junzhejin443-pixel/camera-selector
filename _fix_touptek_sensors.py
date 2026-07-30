"""Fill ToupTek empty sensors from official product pages + series rules.

Do NOT map 15µm China-made SWIR to Sony IMX990/991 (those are 5µm SWIR1300/330).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "touptek_cameras.json"

BAD = {
    "",
    "-",
    "—",
    "n/a",
    "na",
    "null",
    "none",
    "cmos",
    "ccd",
    "sensor",
    "unknown",
    "定制",
    "custom",
    "emccd",
    "scmos",
    "ingaas",
}


def empty_sensor(v) -> bool:
    if v is None:
        return True
    s = str(v).strip()
    if not s or s.lower() in BAD:
        return True
    if re.fullmatch(r"(teledyne\s*)?(e2v\s*)?ccd", s.lower()):
        return True
    return False


def apply(r: dict, sensor: str, source: str, conf: str, note: str, extra: dict | None = None) -> None:
    old = r.get("sensor")
    r["sensor"] = sensor
    r["sensor_raw"] = r.get("sensor_raw") or sensor
    r["chip_vendor_guess"] = guess_sensor_vendor(sensor) or r.get("chip_vendor_guess")
    # descriptive class tags
    if sensor.startswith("CN-InGaAs"):
        r["chip_vendor_guess"] = "China OEM"
    if "中芯热成" in sensor or sensor.startswith("CN-CQD"):
        r["chip_vendor_guess"] = "中芯热成"
    if sensor.startswith("BG"):
        r["chip_vendor_guess"] = guess_sensor_vendor(sensor) or "BrightnessGate"
    if sensor.startswith("FlatPanel"):
        r["chip_vendor_guess"] = "Unknown"
    r["sensor_confidence"] = conf
    r["sensor_source"] = source
    r["_sensor_source"] = source
    if extra:
        for k, v in extra.items():
            if v is not None and (r.get(k) is None or k in ("pixel_um", "shutter", "optical_format")):
                # only fill missing optical unless forced
                if k in ("optical_format",) and r.get(k):
                    pass
                else:
                    r[k] = v
    prev = r.get("remark") or ""
    tag = f"sensor_fill: {old} -> {sensor}; {note}"
    if "sensor_fill" not in prev:
        r["remark"] = f"{prev} | {tag}".strip(" |")


def classify(m: str, series: str | None, r: dict) -> tuple[str, str, str, str, dict] | None:
    """Return (sensor, source, conf, note, extra) or None."""
    mu = (m or "").upper()
    ser = (series or "").lower()

    # --- Official PN ---
    if mu.startswith("SCMOS00920"):
        return (
            "BG0703",
            "touptek_official_SCMOS00920KPA",
            "high",
            "official page: BrightnessGate BG0703 (C) 1280x720 4.5um",
            {"shutter": "Rolling", "pixel_um": 4.5},
        )

    # IUE large flat panel — official only says CMOS Sensor
    if mu.startswith("IUE1800"):
        return (
            "FlatPanel-CMOS-96um",
            "touptek_official_IUE_flat_panel",
            "high",
            "official: 大面阵平板探测器 96um, no public silicon PN",
            {"shutter": "Rolling", "pixel_um": 96.0},
        )

    # CQD quantum-dot SWIR first (334/335/336, series 300-1700)
    # Vendor: 中芯热成科技(北京) — infrared colloidal quantum-dot FPA
    if re.match(r"SWIR33[456]", mu) or "300-1700" in ser or "cqd" in ser:
        return (
            "中芯热成-CQD-15um",
            "touptek_cqd_series_zhongxin_recheng",
            "high",
            "CQD SWIR 15um FPA vendor 中芯热成科技(北京); not InGaAs/Sony PN",
            {"shutter": "Global", "pixel_um": 15.0},
        )

    # --- SWIR China-made InGaAs 1.3MP 15um (NOT IMX990) ---
    if re.match(r"SWIR130[23]", mu) or "900-1700-13mp" in ser:
        return (
            "CN-InGaAs-15um",
            "touptek_series_china_ingaas_15um",
            "high",
            "official SWIR1302/1303: China-made InGaAs 1280x1024 15um (≠ Sony IMX990 5um)",
            {"shutter": "Global", "pixel_um": 15.0},
        )

    # SWIR VGA China InGaAs 900-1700 (331/339) and extended 400-2500 (333/E0417)
    if re.match(r"SWIR33[139]", mu) or "900-1700-vga" in ser or ser == "400-2500":
        return (
            "CN-InGaAs-15um",
            "touptek_series_china_ingaas_15um_vga",
            "high",
            "official SWIR331/339/E-series: China-made InGaAs 640x512 15um (≠ IMX991 5um)",
            {"shutter": "Global", "pixel_um": 15.0},
        )

    # linescan 2048 InGaAs
    if re.match(r"SWIR2048", mu) or "linescan" in ser:
        return (
            "CN-InGaAs-12.5um",
            "touptek_series_china_ingaas_linescan",
            "high",
            "official: China-made SWIR InGaAs 2048 line 12.5um, no public PN",
            {"shutter": "Global", "pixel_um": 12.5},
        )

    # sNIRII NIR-II in-vivo
    if "SNIRII" in mu or "snirii" in ser:
        return (
            "CN-InGaAs-15um",
            "touptek_series_snirii",
            "medium",
            "sNIRII 640x512@15 NIR-II class; no public PN → InGaAs-class 15um tag",
            {"shutter": "Global", "pixel_um": 15.0},
        )

    # catch remaining SWIR with 15um empty
    if mu.startswith("SWIR") and r.get("pixel_um") and abs(float(r["pixel_um"]) - 15.0) < 0.2:
        return (
            "CN-InGaAs-15um",
            "touptek_swir_15um_fallback",
            "medium",
            "SWIR 15um empty PN → China-made InGaAs class (not Sony SenSWIR 5um)",
            {"shutter": r.get("shutter") or "Global"},
        )

    return None


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    skipped = []
    for r in rows:
        if not empty_sensor(r.get("sensor")):
            continue
        m = r.get("model") or ""
        rule = classify(m, r.get("series"), r)
        if not rule:
            skipped.append(m)
            continue
        sensor, source, conf, note, extra = rule
        apply(r, sensor, source, conf, note, extra)
        n += 1
        print(f"fill {m}: -> {sensor}")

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

    still = sum(1 for r in rows if empty_sensor(r.get("sensor")))
    print(f"[done] filled={n} still_empty={still}")
    if skipped:
        print("skipped:", skipped)


if __name__ == "__main__":
    main()
