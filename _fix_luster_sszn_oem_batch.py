"""Fix remaining 凌云光 SH* high-speed sensors as 深视 OEM rebrands.

Already aligned: SH3-108, SH6-113/116/207/504/505/802.
Remaining collisions:
  SH8-130  Luster PYTHON1300  vs  深视 GSPRINT4501 (but both claim BSI 20um —
           GSPRINT4501 datasheet is 14.6um; use BSI Custom CMOS for physics,
           and correct 深视 SH8-* the same way)
  SHS-101  Luster PYTHON1300  vs  深视 GSENSE  (same 1280x864@10@1800)
  SHS-201  Luster LUX19HS     vs  深视 GSPRINT4510 (same 1920x1080@10@1100;
           深视 SH2-20x also GSPRINT4510@10um — platform convention)
Also fix SH6-802 res_h 2047 -> 2048.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"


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


def apply_luster() -> int:
    path = CLEAN / "luster_cameras.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    fixes = {
        "SH8-130": (
            "BSI Custom CMOS",
            "SSZN/Gpixel-class",
            "high",
            "OEM 深视 SH8: official BSI 20um 1280x1024@~30k fps; "
            "was PYTHON1300 (4.8um impossible). Not GSPRINT4501 (14.6um).",
        ),
        "SHS-101": (
            "GSENSE",
            "Gpixel",
            "medium_high",
            "OEM 深视 SHS-101: same 1280x864@10um@1800fps; align sensor=GSENSE; was PYTHON1300",
        ),
        "SHS-201": (
            "GSPRINT4510",
            "Gpixel",
            "high",
            "OEM 深视 SHS-201 / SH2-20x platform: 1920x1080@10um@1100fps => GSPRINT4510 class; "
            "was LUX19HS (plausible alt, prefer OEM peer)",
        ),
    }
    n = 0
    for r in rows:
        model = (r.get("model") or "").strip()
        if model.startswith("SH6-802"):
            if r.get("res_h") in (2047, "2047"):
                r["res_h"] = 2048
                print(f"  {model}: res_h 2047 -> 2048")
                n += 1
        if model not in fixes and not any(model.startswith(k) for k in fixes):
            continue
        key = model if model in fixes else next(
            (k for k in fixes if model.startswith(k)), None
        )
        if not key:
            continue
        sensor, vendor, conf, note = fixes[key]
        old = r.get("sensor")
        if old == sensor and "OEM" in (r.get("sensor_source") or ""):
            continue
        r["sensor"] = sensor
        r["sensor_manufacturer"] = vendor
        r["chip_vendor_guess"] = vendor
        r["sensor_confidence"] = conf
        r["sensor_source"] = note
        r["sensor_note"] = "凌云光 SH 系列 = 深视智能平台 OEM/贴牌分销"
        prev = r.get("remark") or ""
        tag = f"sensor_fix: {old!r} -> {sensor}; {note}"
        if tag[:40] not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        print(f"  [luster] {model}: {old!r} -> {sensor}")
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(path, rows)
    return n


def apply_sszn_sh8() -> int:
    """Correct 深视 SH8-* : 20um BSI not GSPRINT4501 (14.6um)."""
    path = CLEAN / "sszn_cameras.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        model = (r.get("model") or "").strip()
        if not model.startswith("SH8-"):
            continue
        try:
            px = float(r.get("pixel_um") or 0)
        except Exception:
            px = 0
        if abs(px - 20) > 0.5 and abs(px - 14.6) > 0.5:
            # only touch 20um class
            if abs(px - 20) > 1:
                continue
        old = r.get("sensor")
        if old == "BSI Custom CMOS":
            continue
        r["sensor"] = "BSI Custom CMOS"
        r["sensor_manufacturer"] = "SSZN"
        r["chip_vendor_guess"] = "SSZN"
        r["sensor_confidence"] = "high"
        r["sensor_source"] = (
            "official SH8: BSI 20um 1280x1024 ultra-high-speed; "
            "was GSPRINT4501 (native 14.6um — pitch mismatch)"
        )
        r["sensor_note"] = "BSI back-illuminated custom HS CMOS 20um (not GSPRINT4501)"
        prev = r.get("remark") or ""
        tag = f"sensor_fix: {old!r} -> BSI Custom CMOS; SH8 BSI 20um"
        if "BSI Custom CMOS" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        print(f"  [sszn] {model}: {old!r} -> BSI Custom CMOS")
    if n:
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        write_csv(path, rows)
    return n


def main() -> None:
    n1 = apply_luster()
    n2 = apply_sszn_sh8()
    print(f"[done] luster={n1} sszn_sh8={n2}")


if __name__ == "__main__":
    main()
