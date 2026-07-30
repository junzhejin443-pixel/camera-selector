"""Fix iTek linescan: Teledyne DALSA is not a merchant line-scan chip vendor.

Official i-tek.cn only publishes 'Global Shutter CMOS' (no PN). DALSA cameras
use their own silicon; they do not sell bare sensors to camera OEMs like iTek.

Replace bogus 'Teledyne DALSA' / 'Sony ICX' labels with curated ams Dragster /
known-line-scan PNs from curated_sensors.json + heuristic for missing models.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLEAN = ROOT / "scrapers" / "storage" / "clean" / "itek_linescan_cameras.json"
CURATED = ROOT / "scrapers" / "storage" / "curated_sensors.json"

# Extra curated entries for models that were missing (pixel-size / line-count match).
# Confidence: industry-common silicon matching public res + pixel pitch; iTek does not publish PN.
EXTRA_CURATED: dict[str, dict] = {
    # 2K 7um mono / multi-line → ams Dragster DR-2K-7 family
    "PA2KGV-80KM": {
        "sensor": "DR-2K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 2K 7um (pixel match; iTek no PN)",
    },
    "PN2KCL-400KM": {
        "sensor": "DR-2K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 2K 7um (pixel match; iTek no PN)",
    },
    "PN2KGV-140KM": {
        "sensor": "DR-2K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 2K 7um (pixel match; iTek no PN)",
    },
    "PN2KCL-113KC": {
        "sensor": "DR-2K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 2K 7um trilinear variant (pixel match; iTek no PN)",
    },
    "PN2KGV-48KC": {
        "sensor": "DR-2K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 2K 7um trilinear variant (pixel match; iTek no PN)",
    },
    "PN2KCL-92KT4": {
        "sensor": "DR-2K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 2K 7um quad-line variant (pixel match; iTek no PN)",
    },
    # 8K multi-line color → same DR-8K-7 family as other PN8K
    "PN8KCL-33KC2": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 8K multi-line color (pixel match; iTek no PN)",
    },
    "PN8KCXP10-37KC2": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "ams Dragster 8K multi-line color (pixel match; iTek no PN)",
    },
    # PR8K wrongly tagged Sony ICX (area CCD family, not line-scan OEM silicon)
    "PR8KXGV-37KC2": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "was Sony ICX (invalid for linescan); DR-8K-7 heuristic",
    },
    "PR8KXGV-50KT4": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "was Sony ICX (invalid for linescan); DR-8K-7 heuristic",
    },
    "PR8KXGV-80KT": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "was Sony ICX (invalid for linescan); DR-8K-7 heuristic",
    },
    "PR8KCL-33KC4": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "was Sony ICX (invalid for linescan); DR-8K-7 heuristic",
    },
    "PR8KXGV2-95KC4": {
        "sensor": "DR-8K-7",
        "chip_vendor": "ams/CMOSIS",
        "source": "was Sony ICX (invalid for linescan); DR-8K-7 heuristic",
    },
}


def _as_float(v) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"[\d.]+", str(v))
        return float(m.group(0)) if m else None


def main() -> None:
    rows = json.loads(CLEAN.read_text(encoding="utf-8"))
    curated_all = json.loads(CURATED.read_text(encoding="utf-8"))
    itek = curated_all.setdefault("itek", {})

    # merge extra into curated file
    for model, meta in EXTRA_CURATED.items():
        if model not in itek:
            itek[model] = meta
        else:
            # refresh if previous was wrong vendor families
            old = itek[model].get("sensor", "")
            if old in ("Teledyne DALSA", "Sony ICX", "ICX"):
                itek[model] = meta

    # also ensure DR-* vendor is never DALSA in curated
    for model, meta in list(itek.items()):
        sens = str(meta.get("sensor") or "")
        if sens.startswith("DR-") or re.match(r"^DR\d", sens):
            meta["chip_vendor"] = "ams/CMOSIS"
            if "DALSA" in str(meta.get("source") or "").upper():
                meta["source"] = meta.get("source", "").replace("DALSA", "ams Dragster")
        if sens in ("Teledyne DALSA", "Sony ICX") or "DALSA" in sens.upper() and not sens.startswith("EV"):
            # drop junk curated entries if any
            pass

    bad_sensors = {"Teledyne DALSA", "Sony ICX", "ICX", "DALSA"}
    fixed = 0
    still_bad = []

    for r in rows:
        model = r.get("model") or ""
        sens = (r.get("sensor") or "").strip()
        vendor = (r.get("chip_vendor_guess") or r.get("sensor_manufacturer") or "").strip()

        need_fix = (
            sens in bad_sensors
            or "DALSA" in sens.upper()
            or (sens == "Sony ICX")
            or ("DALSA" in vendor.upper() and not sens.startswith("EV"))
        )

        # also fix rows whose vendor says ams but sensor still says DALSA
        if sens == "Teledyne DALSA":
            need_fix = True

        if not need_fix and model not in EXTRA_CURATED:
            # still apply curated if present and current is empty? skip
            continue

        meta = itek.get(model) or EXTRA_CURATED.get(model)
        if not meta:
            still_bad.append((model, sens, r.get("res_w"), r.get("pixel_um")))
            continue

        new_s = meta["sensor"]
        new_v = meta.get("chip_vendor") or "ams/CMOSIS"
        r["sensor"] = new_s
        r["chip_vendor_guess"] = new_v
        r["sensor_manufacturer"] = new_v
        r["_sensor_source"] = "curated_fixed_no_dalsa"
        r["sensor_source"] = meta.get("source") or "curated"
        r["sensor_confidence"] = "medium"  # inferred; iTek does not publish PN
        r["remark"] = (
            "芯片PN为规格匹配推断（官网仅写Global Shutter CMOS；"
            "Teledyne DALSA不对外售卖线扫裸芯片）"
        )
        fixed += 1

    # second pass: any remaining Teledyne DALSA → clear rather than leave wrong
    for r in rows:
        sens = (r.get("sensor") or "").strip()
        if sens in bad_sensors or sens == "Teledyne DALSA":
            r["sensor"] = None
            r["chip_vendor_guess"] = None
            r["sensor_manufacturer"] = None
            r["_sensor_source"] = "cleared_invalid_dalsa"
            r["sensor_confidence"] = "none"
            r["remark"] = "原Teledyne DALSA/Sony ICX标签无效（非OEM可购线扫芯片），已清空待策展"
            still_bad.append((r.get("model"), sens, r.get("res_w"), r.get("pixel_um")))

    CLEAN.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    curated_all["itek"] = itek
    CURATED.write_text(json.dumps(curated_all, ensure_ascii=False, indent=2), encoding="utf-8")

    from collections import Counter

    c = Counter((r.get("sensor") or "(empty)", r.get("chip_vendor_guess") or "") for r in rows)
    print(f"fixed={fixed} still_problem={len(still_bad)} total={len(rows)}")
    if still_bad:
        print("still_problem sample:")
        for x in still_bad[:20]:
            print(" ", x)
    print("distribution:")
    for k, v in c.most_common(30):
        print(f"  {v:3d}  {k[0]}  |  {k[1]}")


if __name__ == "__main__":
    main()
