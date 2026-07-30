"""Fix MindVision (迈德威视) wrong sensor tags + linescan DALSA placeholders.

Area: rematch clear PN errors from strong mismatch report.
Linescan: Teledyne DALSA is not an OEM bare-chip vendor → Gpixel GL/GLT by res/pixel.
Also correct sensor_library PYTHON2000 (true size 1920x1200@4.8, not 1984x1264).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
AREA = CLEAN / "mindvision_cameras.json"
LINE = CLEAN / "mindvision_linescan_cameras.json"
LIB = CLEAN / "sensor_library.json"
CURATED = Path(__file__).resolve().parent / "scrapers" / "storage" / "curated_sensors.json"


def fnum(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"[\d.]+", str(v))
        return float(m.group(0)) if m else None


def fix_sensor_library_python2000() -> None:
    if not LIB.exists():
        return
    lib = json.loads(LIB.read_text(encoding="utf-8"))
    n = 0
    for s in lib:
        name = (s.get("sensor") or s.get("sensor_key") or "").upper().replace(" ", "")
        if name in {"PYTHON2000", "PYTHON2000P1", "NOIP1SN2000A"}:
            s["res_w"] = 1920
            s["res_h"] = 1200
            s["pixel_um"] = 4.8
            s["mp"] = 2.3
            s["res_text"] = "1920x1200"
            s["remark"] = (s.get("remark") or "") + " | fixed to onsemi PYTHON2000 datasheet 1920x1200@4.8"
            n += 1
    if n:
        LIB.write_text(json.dumps(lib, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"sensor_library PYTHON2000 fixed rows={n}")


# Exact model prefix / full model overrides (area)
# (match_fn via startswith or full) 
AREA_RULES: list[tuple[str, str, str, str]] = [
    # MV-GE1600 / SUA1600: 16MP 1/2.3" 4608x3546@1.34 → IMX206 (not IMX571 26MP 3.76um)
    ("MV-GE1600", "IMX206", "Sony", "16MP 1/2.3 1.34um → IMX206 (was IMX571)"),
    ("MV-SUA1600", "IMX206", "Sony", "16MP 1/2.3 1.34um → IMX206 (was IMX571)"),
    # 640x480@4.8 → PYTHON300 class (was AR0135 1.2MP)
    ("MV-GE34G", "PYTHON300", "onsemi", "VGA 4.8um → PYTHON300 (was AR0135)"),
    ("MV-SUA34G", "PYTHON300", "onsemi", "VGA 4.8um → PYTHON300 (was AR0135)"),
    # 640x480@8.0 → keep family as large-pixel VGA; KAI-0340 is 7.4um CCD
    ("MV-GE33G", "KAI-0340", "onsemi", "VGA ~7.4–8um → KAI-0340 class (was AR0135)"),
    # 1280x1080@2.7 AR0134 wrong — no clean library hit; clear later if still wrong
]

# PYTHON2000 on 1920x1200 is CORRECT — just mark high conf
PYTHON2000_PREFIXES = (
    "MV-GE202G",
    "MV-SUA202G",
)


def linescan_gpixel(r: dict) -> tuple[str, str, str] | None:
    w, h, px = fnum(r.get("res_w")), fnum(r.get("res_h") or 1), fnum(r.get("pixel_um"))
    if w is None or px is None:
        return None
    if abs(px - 3.5) < 0.25 and w >= 16000:
        return "GL3516", "Gpixel", "16K 3.5um → GL3516"
    if abs(px - 7.0) < 0.25:
        if w >= 8000:
            return "GL7008", "Gpixel", "8K 7um → GL7008"
        if w >= 4000:
            return "GL7004", "Gpixel", "4K 7um → GL7004"
        if w >= 2000:
            return "GL3504", "Gpixel", "2K 7um → GL3504"
    if abs(px - 5.0) < 0.25:
        if h and h >= 64:
            if w >= 16000:
                return "GLT5016", "Gpixel", "16K TDI 5um → GLT5016"
            if w >= 8000:
                return "GLT5009", "Gpixel", "8K TDI 5um → GLT5009"
            if w >= 4000:
                return "GLT5008BSI", "Gpixel", "4K-class TDI 5um → GLT5008BSI family"
        if w >= 16000:
            return "GL5016", "Gpixel", "16K 5um → GL5016"
        if w >= 8000:
            return "GL5008", "Gpixel", "8K 5um → GL5008"
    return None


def apply_area(rows: list[dict], curated: dict) -> list[dict]:
    log = []
    for r in rows:
        model = r.get("model") or ""
        old = (r.get("sensor") or "").strip()
        changed = False
        new_s = old
        note = ""
        vendor = r.get("chip_vendor_guess")

        for pref, sens, vend, n in AREA_RULES:
            if model.startswith(pref):
                new_s, vendor, note = sens, vend, n
                changed = True
                break

        if not changed and any(model.startswith(p) for p in PYTHON2000_PREFIXES):
            # confirm correct
            new_s = "PYTHON2000"
            vendor = "onsemi"
            note = "onsemi PYTHON2000 1920x1200@4.8 (datasheet; library was wrong)"
            if old.upper().replace(" ", "") != "PYTHON2000":
                changed = True
            else:
                r["sensor_confidence"] = "high"
                r["sensor_source"] = note
                r["remark"] = note
                curated[model] = {
                    "sensor": new_s,
                    "chip_vendor": vendor,
                    "source": note,
                    "confidence": "high",
                }
                continue

        # MV-SUA135GM special
        if model.startswith("MV-SUA135") and old.upper().startswith("AR0134"):
            # 1280x1080@2.7 no reliable PN — clear wrong AR0134
            new_s, vendor, note = "", None, "cleared wrong AR0134 (1280x1080@2.7 ≠ 1280x960@3.75)"
            changed = True

        if not changed:
            continue

        if not new_s:
            r["sensor"] = None
            r["chip_vendor_guess"] = None
            r["sensor_confidence"] = "none"
            r["sensor_source"] = note
            r["_sensor_source"] = "mindvision_clear"
            r["remark"] = note
            if model in curated:
                del curated[model]
        else:
            r["sensor"] = new_s
            r["chip_vendor_guess"] = vendor or guess_sensor_vendor(new_s)
            r["sensor_confidence"] = "medium_high"
            r["sensor_source"] = note
            r["_sensor_source"] = "mindvision_respec"
            r["remark"] = f"芯片重匹配: {old} → {new_s}; {note}"
            curated[model] = {
                "sensor": new_s,
                "chip_vendor": r["chip_vendor_guess"],
                "source": note,
                "confidence": "medium_high",
            }
        log.append({"model": model, "old": old, "new": new_s or "", "note": note, "kind": "area"})
    return log


def apply_linescan(rows: list[dict], curated: dict) -> list[dict]:
    log = []
    for r in rows:
        model = r.get("model") or ""
        old = (r.get("sensor") or "").strip()
        if old not in {"Teledyne DALSA", "DALSA"} and "DALSA" not in old.upper():
            continue
        picked = linescan_gpixel(r)
        if not picked:
            r["sensor"] = None
            r["chip_vendor_guess"] = None
            r["sensor_confidence"] = "none"
            r["remark"] = "原 Teledyne DALSA 占位无效，且无法按 res/像元匹配 Gpixel"
            r["_sensor_source"] = "mindvision_clear_dalsa"
            log.append({"model": model, "old": old, "new": "", "note": "cleared DALSA", "kind": "linescan"})
            continue
        sens, vend, note = picked
        r["sensor"] = sens
        r["chip_vendor_guess"] = vend
        r["sensor_confidence"] = "medium"
        r["sensor_source"] = note
        r["_sensor_source"] = "mindvision_dalsa_to_gpixel"
        r["remark"] = f"DALSA占位→{sens}; {note}; DALSA不对外售线扫裸片"
        curated[model] = {
            "sensor": sens,
            "chip_vendor": vend,
            "source": note,
            "confidence": "medium",
        }
        log.append({"model": model, "old": old, "new": sens, "note": note, "kind": "linescan"})
    return log


def main() -> None:
    fix_sensor_library_python2000()

    area = json.loads(AREA.read_text(encoding="utf-8"))
    line = json.loads(LINE.read_text(encoding="utf-8")) if LINE.exists() else []
    curated_all = json.loads(CURATED.read_text(encoding="utf-8")) if CURATED.exists() else {}
    mv = curated_all.setdefault("mindvision", {})

    log = apply_area(area, mv) + apply_linescan(line, mv)

    AREA.write_text(json.dumps(area, ensure_ascii=False, indent=2), encoding="utf-8")
    if line:
        LINE.write_text(json.dumps(line, ensure_ascii=False, indent=2), encoding="utf-8")
    curated_all["mindvision"] = mv
    CURATED.write_text(json.dumps(curated_all, ensure_ascii=False, indent=2), encoding="utf-8")

    logp = CLEAN / "mindvision_chip_fix_log.csv"
    if log:
        with logp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(log[0].keys()))
            w.writeheader()
            w.writerows(log)

    print(f"changed={len(log)}")
    for row in log:
        print(f"  [{row['kind']}] {row['model']}: {row['old']} -> {row['new']}  ({row['note']})")


if __name__ == "__main__":
    main()
