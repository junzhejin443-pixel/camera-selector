"""Fix 埃科 area-scan cameras whose sensor PN conflicts with res/pixel.

Official i-tek often only publishes sensor type; curated/wrong PN was filled.
Rematch against sensor_library + known Sony industrial parts by res+pixel.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CLEAN = ROOT / "scrapers" / "storage" / "clean"
ITEK = CLEAN / "itek_cameras.json"
LIB = CLEAN / "sensor_library.json"
CURATED = ROOT / "scrapers" / "storage" / "curated_sensors.json"
MISMATCH = CLEAN / "cam_vs_chip_mismatches.json"


def fnum(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"[\d.]+", str(v))
        return float(m.group(0)) if m else None


def load_chips() -> list[dict]:
    chips = []
    for path in [LIB, *CLEAN.glob("*_sensors.json")]:
        if not path.exists() or "linescan" in path.name:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rows = data if isinstance(data, list) else []
        for r in rows:
            name = (r.get("sensor") or r.get("model") or "").strip()
            if not name or len(name) < 4:
                continue
            # skip brand placeholders
            if re.match(r"^(Gpixel|Sony|Aptina|Unknown|定制)$", name, re.I):
                continue
            rw, rh, px = fnum(r.get("res_w")), fnum(r.get("res_h")), fnum(r.get("pixel_um"))
            if rw is None or px is None:
                continue
            chips.append(
                {
                    "sensor": name,
                    "res_w": rw,
                    "res_h": rh,
                    "pixel_um": px,
                    "mp": fnum(r.get("mp")),
                    "vendor": r.get("chip_vendor") or r.get("chip_vendor_guess") or "Unknown",
                    "source": path.name,
                }
            )
    return chips


# Manual high-confidence overrides when library is thin / multi-name families
# (res_w, res_h, pixel) -> (sensor, vendor, note)
MANUAL: dict[tuple, tuple[str, str, str]] = {
    # 6.3MP rolling 2.4um — classic IMX178, not IMX252 (3.2MP 3.45)
    (3072, 2048, 2.4): ("IMX178", "Sony", "6.3MP 2.4um RS → IMX178"),
    (3088, 2064, 2.4): ("IMX178", "Sony", "6.3MP 2.4um RS → IMX178"),
    # 5MP GS 3.45
    (2448, 2048, 3.45): ("IMX264", "Sony", "5MP GS 3.45 → IMX264"),
    (2464, 2056, 3.45): ("IMX250", "Sony", "5MP GS 3.45 → IMX250"),
    (2048, 1536, 3.45): ("IMX265", "Sony", "3.2MP GS 3.45 → IMX265"),
    (1440, 1080, 3.45): ("IMX273", "Sony", "1.6MP GS 3.45 → IMX273"),
    (728, 544, 6.9): ("IMX287", "Sony", "0.4MP GS 6.9 → IMX287"),
    (5472, 3648, 2.4): ("IMX183", "Sony", "20MP 2.4um → IMX183"),
    # Pregius S 2.74um family
    (5312, 3032, 2.74): ("IMX542", "Sony", "16MP 2.74um → IMX542 (was IMX264)"),
    (5320, 3032, 2.74): ("IMX542", "Sony", "16MP 2.74um → IMX542"),
    (5312, 3040, 2.74): ("IMX532", "Sony", "16MP 2.74um → IMX532"),
    (4496, 4504, 2.74): ("IMX541", "Sony", "20MP 2.74um → IMX541 (was IMX264)"),
    (4504, 4504, 2.74): ("IMX541", "Sony", "20MP 2.74um → IMX541"),
    (4512, 4512, 2.74): ("IMX541", "Sony", "20MP 2.74um → IMX541"),
    (5312, 4600, 2.74): ("IMX530", "Sony", "24MP 2.74um → IMX530 (was IMX264)"),
    (5312, 4608, 2.74): ("IMX530", "Sony", "24MP 2.74um → IMX530"),
    (5320, 4600, 2.74): ("IMX530", "Sony", "24MP 2.74um → IMX530"),
    (5320, 4608, 2.74): ("IMX540", "Sony", "24MP 2.74um → IMX540"),
    (5328, 4608, 2.74): ("IMX540", "Sony", "24MP 2.74um → IMX540"),
    # Canon 120MP 2.2um
    (13248, 9176, 2.2): ("120MXS", "Canon", "121MP 2.2um → Canon 120MXS (was IMX411)"),
    (13272, 9176, 2.2): ("120MXS", "Canon", "121MP 2.2um → Canon 120MXS"),
    # large-pixel 15MP CCD
    (4768, 3190, 7.52): ("KAI-16070", "onsemi", "15MP ~7.4um → KAI-16070 (was IMX422)"),
    (4864, 3232, 7.4): ("KAI-16070", "onsemi", "15MP 7.4um → KAI-16070"),
    # 2.8MP GS 4.5um — IMX421 family (not IMX420 exact)
    (1936, 1472, 4.5): ("IMX421", "Sony", "2.8MP 4.5um → IMX421 (was IMX420)"),
    (1936, 1464, 4.5): ("IMX421", "Sony", "2.8MP 4.5um → IMX421"),
    # ~2MP 2.8um
    (1908, 1198, 2.8): ("IMX136", "Sony", "~2MP 2.8um → IMX136 (was IMX252)"),
    (1920, 1200, 2.8): ("IMX136", "Sony", "~2MP 2.8um → IMX136"),
    # 2MP high-speed 5.6um
    (2048, 1200, 5.6): ("CMV2000", "ams/CMOSIS", "2MP 5.5um class → CMV2000 (was IMX265)"),
    (2048, 1088, 5.5): ("CMV2000", "ams/CMOSIS", "2MP 5.5um → CMV2000"),
}


def score_chip(cam_w, cam_h, cam_px, chip: dict) -> float | None:
    sw, sh, spx = chip["res_w"], chip.get("res_h"), chip["pixel_um"]
    if abs(cam_px - spx) > 0.2 and abs(cam_px - spx) / max(spx, 0.01) > 0.08:
        return None
    # width must be close (allow small marketing crop)
    if abs(cam_w - sw) > 64 and abs(cam_w - sw) / max(sw, 1) > 0.03:
        return None
    sc = 0.0
    sc += max(0, 100 - abs(cam_w - sw) * 0.5)
    if cam_h is not None and sh is not None:
        if abs(cam_h - sh) > 64 and abs(cam_h - sh) / max(sh, 1) > 0.05:
            # allow half/binning
            if not (abs(cam_h * 2 - sh) <= 64 or abs(cam_h - sh * 2) <= 64):
                return None
        sc += max(0, 80 - abs(cam_h - sh) * 0.3)
    sc += max(0, 50 - abs(cam_px - spx) * 40)
    # prefer real PNs with digits
    if re.search(r"\d", chip["sensor"]):
        sc += 10
    if chip["sensor"].upper().startswith("IMX"):
        sc += 5
    return sc


def pick(cam: dict, chips: list[dict]) -> tuple[str, str, str] | None:
    w, h, px = fnum(cam.get("res_w")), fnum(cam.get("res_h")), fnum(cam.get("pixel_um"))
    if w is None or px is None:
        return None

    key = (int(w), int(h) if h else 0, round(px, 2))
    # try exact manual
    for (mw, mh, mpx), (sens, vend, note) in MANUAL.items():
        if abs(w - mw) <= 16 and (h is None or abs(h - mh) <= 24) and abs(px - mpx) <= 0.05:
            if sens is None:
                break
            return sens, vend, note

    best = None
    best_sc = -1.0
    for ch in chips:
        sc = score_chip(w, h, px, ch)
        if sc is not None and sc > best_sc:
            best_sc = sc
            best = ch
    if best and best_sc >= 120:
        return best["sensor"], best.get("vendor") or "Unknown", f"lib match score={best_sc:.0f} from {best['source']}"
    if best and best_sc >= 90:
        return best["sensor"], best.get("vendor") or "Unknown", f"lib match weak score={best_sc:.0f}"
    return None


def main() -> None:
    cams = json.loads(ITEK.read_text(encoding="utf-8"))
    chips = load_chips()
    curated_all = json.loads(CURATED.read_text(encoding="utf-8")) if CURATED.exists() else {}
    itek_c = curated_all.setdefault("itek", {})

    # models that appear in high mismatch for 埃科
    mismatch_models: set[str] = set()
    if MISMATCH.exists():
        rep = json.loads(MISMATCH.read_text(encoding="utf-8"))
        for m in rep.get("high_mismatches", []) + rep.get("medium_mismatches", []):
            if m.get("brand") in ("埃科", "I-TEK", "iTek") or "埃科" in str(m.get("brand") or ""):
                if m.get("model"):
                    mismatch_models.add(m["model"])

    changed = []
    skipped = []
    cleared = []
    for cam in cams:
        model = cam.get("model") or ""
        old = (cam.get("sensor") or "").strip()
        must = model in mismatch_models
        picked = pick(cam, chips)
        if not picked:
            if must and old:
                # drop clearly wrong PN rather than keep misleading chip
                cam["sensor"] = None
                cam["chip_vendor_guess"] = None
                cam["sensor_source"] = "cleared_unresolved_mismatch"
                cam["_sensor_source"] = "itek_area_clear"
                cam["sensor_confidence"] = "none"
                cam["remark"] = (
                    f"原芯片 {old} 与 res/像元不符且无法可靠重匹配，已清空"
                )
                if model in itek_c:
                    del itek_c[model]
                cleared.append((model, old, cam.get("res_w"), cam.get("res_h"), cam.get("pixel_um")))
            elif must:
                skipped.append((model, old, cam.get("res_w"), cam.get("res_h"), cam.get("pixel_um")))
            continue
        new_s, new_v, note = picked
        new_s = re.sub(r"\s+", "", new_s)
        if old.upper().replace(" ", "") == new_s.upper().replace(" ", ""):
            continue
        if not must and old:
            continue
        cam["sensor"] = new_s
        cam["chip_vendor_guess"] = new_v
        cam["sensor_source"] = note
        cam["_sensor_source"] = "itek_area_respec"
        cam["sensor_confidence"] = "medium"
        cam["remark"] = (
            f"芯片由 res/像元重匹配（原 {old or '空'} → {new_s}）；官网多无 PN"
        )
        itek_c[model] = {
            "sensor": new_s,
            "chip_vendor": new_v,
            "source": note,
        }
        changed.append(
            {
                "model": model,
                "old": old,
                "new": new_s,
                "vendor": new_v,
                "res": f"{cam.get('res_w')}x{cam.get('res_h')}",
                "pixel_um": cam.get("pixel_um"),
                "note": note,
            }
        )

    ITEK.write_text(json.dumps(cams, ensure_ascii=False, indent=2), encoding="utf-8")
    curated_all["itek"] = itek_c
    CURATED.write_text(json.dumps(curated_all, ensure_ascii=False, indent=2), encoding="utf-8")

    # csv log
    log = CLEAN / "itek_area_chip_fix_log.csv"
    if changed:
        with log.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(changed[0].keys()))
            w.writeheader()
            w.writerows(changed)

    print(
        f"changed={len(changed)} cleared={len(cleared)} "
        f"skipped_mismatch_unresolved={len(skipped)}"
    )
    for row in changed:
        print(
            f"  {row['model']}: {row['old']} -> {row['new']}  "
            f"({row['res']}@{row['pixel_um']})  {row['note']}"
        )
    if cleared:
        print("cleared (no reliable match):")
        for s in cleared:
            print(" ", s)
    if skipped:
        print("unresolved:")
        for s in skipped[:40]:
            print(" ", s)


if __name__ == "__main__":
    main()
