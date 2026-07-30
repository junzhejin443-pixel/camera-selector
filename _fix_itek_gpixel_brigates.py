"""Re-tag iTek linescan sensors: prefer Gpixel + Brigates (锐芯微).

Official i-tek.cn does not publish chip PN. Mapping is by res + pixel pitch
against Gpixel public GL/GLT line-scan portfolio and Brigates multi-line TDI
usage already established on PR16K series.

NOT Teledyne DALSA (no bare-chip OEM sales). Avoid ams Dragster as default
for mainland OEMs when Gpixel has a matching GL part.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLEAN = ROOT / "scrapers" / "storage" / "clean" / "itek_linescan_cameras.json"
CURATED = ROOT / "scrapers" / "storage" / "curated_sensors.json"


def pick_sensor(r: dict) -> tuple[str, str, str] | None:
    """Return (sensor, vendor, source) or None to leave unchanged."""
    model = r.get("model") or ""
    sens = (r.get("sensor") or "").strip()
    w = r.get("res_w")
    h = r.get("res_h") or 1
    try:
        px = float(r.get("pixel_um")) if r.get("pixel_um") is not None else None
    except (TypeError, ValueError):
        px = None
    color = (r.get("color") or "").lower()
    prefix = model[:2].upper() if len(model) >= 2 else ""

    # --- already correct families: keep ---
    if sens.startswith("GLT") or sens in ("GL5008", "GL5016", "GL0816"):
        return sens, "Gpixel", f"keep existing Gpixel {sens}"
    if sens.startswith("Brigates") or "Brigates" in sens:
        return sens, "Brigates", "keep existing 锐芯微"
    if sens.startswith("KLI"):
        return sens, "onsemi", "keep onsemi KLI (CCD/SWIR legacy)"
    if sens in ("定制", "Custom"):
        return sens, "Unknown", "keep custom SWIR"
    # High-stage 4K TDI (256) — no matching GLT4K in Gpixel public list; leave e2v
    if sens.startswith("EV2S4K") or (prefix == "PH" and w == 4096 and (h or 0) >= 64):
        return "EV2S4K", "Teledyne e2v", "keep e2v 4K high-stage TDI (no public Gpixel GLT4K)"

    # --- PR multi-line 5 µm color / dual+ mono → 锐芯微 (same family as PR16K) ---
    if prefix == "PR" and px is not None and abs(px - 5.0) < 0.2:
        if w == 16384:
            if h == 1 and color == "mono":
                return "GL5016", "Gpixel", "Gpixel GL5016 16K 5um mono single-line"
            # multi-line mono/color TDI-style on PR16K
            return "Brigates_16K_TDI", "Brigates", "锐芯微 16K multi-line/TDI (PR series)"
        if w in (8192, 8320):
            if h == 1 and color == "mono":
                return "GL5008", "Gpixel", "Gpixel GL5008 8K 5um mono"
            # multi-line 5um → Gpixel GL0816 (8322x16 @5um) preferred for PR8K
            return "GL0816", "Gpixel", "Gpixel GL0816 multi-line 8K-class 5um"

    # --- Gpixel GL by pitch/resolution (main PA/PN/PG/PL CMOS line-scan) ---
    if px is not None and abs(px - 3.5) < 0.2 and w == 16384:
        return "GL3516", "Gpixel", "Gpixel GL3516 16K 3.5um (single/dual)"

    if px is not None and abs(px - 7.0) < 0.2:
        if w == 8192:
            return "GL7008", "Gpixel", "Gpixel GL7008 8K 7um multi-line capable"
        if w == 4096:
            return "GL7004", "Gpixel", "Gpixel GL7004 4K 7um multi-line"
        if w == 2048:
            return "GL3504", "Gpixel", "Gpixel GL3504 2K/4K 3.5+7um dual-array (7um mode)"

    if px is not None and abs(px - 5.0) < 0.2:
        if w == 16384 and h == 1:
            return "GL5016", "Gpixel", "Gpixel GL5016 16K 5um"
        if w == 8192 and h == 1:
            return "GL5008", "Gpixel", "Gpixel GL5008 8K 5um"
        if w in (8192, 8320, 8322) and h and h > 1:
            # multi-line 5um without TDI-256 → GL0816; true TDI already handled as GLT*
            if sens.startswith("GLT"):
                return sens, "Gpixel", f"keep {sens}"
            return "GL0816", "Gpixel", "Gpixel GL0816 multi-line 5um"
        if w == 16384 and h and h > 1:
            return "Brigates_16K_TDI", "Brigates", "锐芯微 16K multi-line/TDI @5um"

    # Replace leftover Dragster / e2v-on-PR / DALSA / ICX
    if sens.startswith("DR-") or sens in ("Teledyne DALSA", "Sony ICX", "EV2S16K4"):
        # last-resort by res only
        if w == 16384 and px and abs(px - 3.5) < 0.2:
            return "GL3516", "Gpixel", "fallback GL3516"
        if w == 8192 and px and abs(px - 7.0) < 0.2:
            return "GL7008", "Gpixel", "fallback GL7008"
        if w == 4096 and px and abs(px - 7.0) < 0.2:
            return "GL7004", "Gpixel", "fallback GL7004"
        if w == 2048 and px and abs(px - 7.0) < 0.2:
            return "GL3504", "Gpixel", "fallback GL3504"
        if w == 16384 and px and abs(px - 5.0) < 0.2:
            if h and h > 1:
                return "Brigates_16K_TDI", "Brigates", "fallback 锐芯微 multi-line"
            return "GL5016", "Gpixel", "fallback GL5016"
        if w == 8192 and px and abs(px - 5.0) < 0.2:
            if h and h > 1:
                return "GL0816", "Gpixel", "fallback GL0816"
            return "GL5008", "Gpixel", "fallback GL5008"

    return None


def main() -> None:
    rows = json.loads(CLEAN.read_text(encoding="utf-8"))
    curated_all = json.loads(CURATED.read_text(encoding="utf-8"))
    itek = curated_all.setdefault("itek", {})

    changed = 0
    for r in rows:
        model = r.get("model") or ""
        old = r.get("sensor")
        picked = pick_sensor(r)
        if not picked:
            continue
        sensor, vendor, source = picked
        if old == sensor and (r.get("chip_vendor_guess") or "") == vendor:
            # still refresh curated
            itek[model] = {
                "sensor": sensor,
                "chip_vendor": vendor,
                "source": source,
            }
            continue

        r["sensor"] = sensor
        r["chip_vendor_guess"] = vendor
        r["sensor_manufacturer"] = vendor
        r["sensor_source"] = source
        r["_sensor_source"] = "gpixel_brigates_respec"
        r["sensor_confidence"] = "medium"
        r["remark"] = (
            "芯片按 res/像元 匹配 Gpixel GL/GLT 或锐芯微 TDI（官网不公布PN；"
            "不以 DALSA/Dragster 为默认）"
        )
        itek[model] = {
            "sensor": sensor,
            "chip_vendor": vendor,
            "source": source,
        }
        changed += 1

    CLEAN.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    curated_all["itek"] = itek
    CURATED.write_text(json.dumps(curated_all, ensure_ascii=False, indent=2), encoding="utf-8")

    # csv
    keys = list(rows[0].keys())
    with CLEAN.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    c = Counter((r.get("sensor") or "(empty)", r.get("chip_vendor_guess") or "") for r in rows)
    print(f"changed={changed} total={len(rows)}")
    print("distribution:")
    for k, v in c.most_common(40):
        print(f"  {v:3d}  {k[0]:20s}  |  {k[1]}")

    vendors = Counter(r.get("chip_vendor_guess") or "?" for r in rows)
    print("by vendor:")
    for k, v in vendors.most_common():
        print(f"  {v:3d}  {k}")


if __name__ == "__main__":
    main()
