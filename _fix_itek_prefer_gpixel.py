"""iTek linescan: prioritize 长光辰芯 Gpixel; 锐芯微 only for rare true-TDI exceptions.

Official site has no chip PN. Match res + pixel_um to public Gpixel GL/GLT parts.
Brigates (锐芯微) is NOT the default multi-line tag — they only sell a few TDI chips.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLEAN = ROOT / "scrapers" / "storage" / "clean" / "itek_linescan_cameras.json"
CURATED = ROOT / "scrapers" / "storage" / "curated_sensors.json"

# Explicit allow-list only — leave empty unless a model is confirmed 锐芯微 TDI.
# (User: 锐芯微只有少量 TDI；默认不往 PR 多线乱贴 Brigates)
BRIGATES_ONLY: set[str] = set()


def gpixel_pick(r: dict) -> tuple[str, str, str]:
    """Always return a (sensor, vendor, source) preference."""
    model = r.get("model") or ""
    w = r.get("res_w")
    h = int(r.get("res_h") or 1)
    try:
        px = float(r.get("pixel_um")) if r.get("pixel_um") is not None else None
    except (TypeError, ValueError):
        px = None
    color = (r.get("color") or "").lower()
    sens = (r.get("sensor") or "").strip()

    # Confirmed 锐芯微 only if on allow-list
    if model in BRIGATES_ONLY:
        return "Brigates_16K_TDI", "Brigates", "explicit 锐芯微 TDI allow-list"

    # Keep SWIR / custom / high-stage already-correct
    if sens.startswith("KLI"):
        return sens, "onsemi", "legacy CCD/SWIR KLI"
    if sens in ("定制", "Custom"):
        return sens, "Unknown", "custom SWIR"
    if sens.startswith("GLT"):
        return sens, "Gpixel", f"Gpixel TDI {sens}"
    # 4K x256 high-stage TDI — no public Gpixel GLT4K; keep e2v
    if sens.startswith("EV2S4K") or (w == 4096 and h >= 64):
        return "EV2S4K", "Teledyne e2v", "4K high-stage TDI (no public Gpixel GLT4K)"

    # --- 长光辰芯 Gpixel priority by pitch / resolution ---
    if px is not None and abs(px - 3.5) < 0.25 and w == 16384:
        return "GL3516", "Gpixel", "Gpixel GL3516 16K 3.5um single/dual"

    if px is not None and abs(px - 7.0) < 0.25:
        if w == 8192:
            return "GL7008", "Gpixel", "Gpixel GL7008 8K 7um"
        if w == 4096:
            return "GL7004", "Gpixel", "Gpixel GL7004 4K 7um multi-line"
        if w == 2048:
            return "GL3504", "Gpixel", "Gpixel GL3504 2K/4K dual-array 7um mode"

    if px is not None and abs(px - 5.0) < 0.25:
        # High-stage TDI already handled via GLT* keep above
        if w == 16384:
            # multi-line / few-stage: still Gpixel GL5016 family (not 锐芯微)
            return "GL5016", "Gpixel", "Gpixel GL5016 16K 5um (single/multi-line)"
        if w in (8192, 8320, 8322):
            if h <= 1:
                return "GL5008", "Gpixel", "Gpixel GL5008 8K 5um mono"
            # multi-line 5um 8K-class
            return "GL0816", "Gpixel", "Gpixel GL0816 multi-line ~8K 5um"
        if w == 9072 and h >= 64:
            return "GLT5009BSI", "Gpixel", "Gpixel GLT5009BSI 9K TDI"

    # Fallbacks for leftover Dragster / Brigates / junk labels
    if w == 16384:
        if px and abs(px - 3.5) < 0.25:
            return "GL3516", "Gpixel", "fallback GL3516"
        return "GL5016", "Gpixel", "fallback GL5016"
    if w == 8192:
        if px and abs(px - 7.0) < 0.25:
            return "GL7008", "Gpixel", "fallback GL7008"
        if h and h > 1:
            return "GL0816", "Gpixel", "fallback GL0816"
        return "GL5008", "Gpixel", "fallback GL5008"
    if w == 4096:
        return "GL7004", "Gpixel", "fallback GL7004"
    if w == 2048 and px and abs(px - 7.0) < 0.25:
        return "GL3504", "Gpixel", "fallback GL3504"
    if w == 2048 and px and abs(px - 14.0) < 0.5:
        return "KLI2113", "onsemi", "fallback KLI2113 14um"

    # keep existing if already Gpixel
    if sens.startswith("GL") or sens.startswith("GLT"):
        return sens, "Gpixel", f"keep {sens}"

    return sens or "unknown", r.get("chip_vendor_guess") or "Unknown", "unchanged"


def main() -> None:
    rows = json.loads(CLEAN.read_text(encoding="utf-8"))
    curated_all = json.loads(CURATED.read_text(encoding="utf-8"))
    itek = curated_all.setdefault("itek", {})

    changed = 0
    for r in rows:
        model = r.get("model") or ""
        old_s, old_v = r.get("sensor"), r.get("chip_vendor_guess")
        sensor, vendor, source = gpixel_pick(r)
        if sensor == "unknown":
            continue
        if old_s != sensor or old_v != vendor:
            changed += 1
        r["sensor"] = sensor
        r["chip_vendor_guess"] = vendor
        r["sensor_manufacturer"] = vendor
        r["sensor_source"] = source
        r["_sensor_source"] = "prefer_gpixel"
        r["sensor_confidence"] = "medium"
        r["remark"] = (
            "优先按 res/像元 匹配长光辰芯 Gpixel GL/GLT；"
            "锐芯微仅用于确认的少量 TDI（默认不贴）；官网不公布 PN"
        )
        itek[model] = {
            "sensor": sensor,
            "chip_vendor": vendor,
            "source": source,
        }

    # scrub any remaining Brigates not on allow-list
    for r in rows:
        if r.get("chip_vendor_guess") == "Brigates" and r.get("model") not in BRIGATES_ONLY:
            sensor, vendor, source = gpixel_pick({**r, "sensor": None})
            r["sensor"] = sensor
            r["chip_vendor_guess"] = vendor
            r["sensor_manufacturer"] = vendor
            r["sensor_source"] = source
            r["_sensor_source"] = "prefer_gpixel_scrub_brigates"
            itek[r["model"]] = {
                "sensor": sensor,
                "chip_vendor": vendor,
                "source": source,
            }
            changed += 1

    CLEAN.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    curated_all["itek"] = itek
    CURATED.write_text(json.dumps(curated_all, ensure_ascii=False, indent=2), encoding="utf-8")

    keys = list(rows[0].keys())
    with CLEAN.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    c = Counter((r.get("sensor") or "?", r.get("chip_vendor_guess") or "?") for r in rows)
    print(f"changed={changed} total={len(rows)} brigates_allow={len(BRIGATES_ONLY)}")
    print("distribution:")
    for k, v in c.most_common(40):
        print(f"  {v:3d}  {k[0]:20s}  |  {k[1]}")
    print("by vendor:")
    for k, v in Counter(r.get("chip_vendor_guess") for r in rows).most_common():
        print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()
