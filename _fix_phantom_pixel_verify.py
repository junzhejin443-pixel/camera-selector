"""Correct Phantom pixel_um after web/official datasheet verification."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "phantom_cameras.json"

# Official Vision Research / Phantom datasheet values (verified 2026-07)
# Only list models that need correction or reaffirmation from wrong prior fill.
FIXES: dict[str, dict] = {
    # C-Series official launch datasheet: Pixel Size 5 µm; C980J 3840x2160 4/3"
    "Phantom C980J": {
        "pixel_um": 5.0,
        "sensor": "ForzaFAST581",
        "sensor_manufacturer": "Forza",
        "chip_vendor_guess": "Forza",
        "res_w": 3840,
        "res_h": 2160,
        "res_text": "3840x2160",
        "note": "VERIFY official C-Series datasheet: 5 um (NOT 20); ForzaFAST581 8MP UHD",
    },
    # KT 1MP BSI = TMX-class 18.5 um (adept KT810)
    "Phantom KT810": {
        "pixel_um": 18.5,
        "note": "VERIFY official KT810: 18.5 um (binned 37); was wrongly 20",
    },
    "Phantom KT1210": {
        "pixel_um": 18.5,
        "note": "VERIFY KT 1MP BSI class 18.5 um",
    },
    "Phantom KT1610": {
        "pixel_um": 18.5,
        "note": "VERIFY KT 1MP BSI class 18.5 um",
    },
    # KT 4.2MP BSI 2560x1664 = 9.27 um (adept KT840 / same as T2540)
    "Phantom KT840": {
        "pixel_um": 9.27,
        "note": "VERIFY official KT840: 9.27 um (binned 18.54)",
    },
    "Phantom KT1240": {
        "pixel_um": 9.27,
        "note": "VERIFY KT 4.2MP BSI 9.27 um",
    },
    "Phantom KT1640": {
        "pixel_um": 9.27,
        "note": "VERIFY KT 4.2MP BSI 9.27 um",
    },
    # T 1MP BSI family
    "Phantom T2110": {
        "pixel_um": 18.5,
        "res_w": 1280,
        "res_h": 800,
        "res_text": "1280x800",
        "note": "VERIFY official T2110: 18.5 um @ 1280x800",
    },
    "Phantom T2410": {
        "pixel_um": 18.5,
        "res_w": 1280,
        "res_h": 800,
        "res_text": "1280x800",
        "note": "VERIFY T2410/T3610 datasheet: 18.5 um (NOT 10)",
    },
    "Phantom T3610": {
        "pixel_um": 18.5,
        "res_w": 1280,
        "res_h": 800,
        "res_text": "1280x800",
        "note": "VERIFY official T3610: 18.5 um @ 1280x800",
    },
    # T 4.2MP BSI
    "Phantom T2540": {
        "pixel_um": 9.27,
        "res_w": 2560,
        "res_h": 1664,
        "res_text": "2560x1664",
        "note": "VERIFY official T2540: 9.27 um @ 2560x1664",
    },
    "Phantom T4040": {
        "pixel_um": 9.27,
        "res_w": 2560,
        "res_h": 1664,
        "res_text": "2560x1664",
        "note": "VERIFY official T4040: 9.27 um (NOT 11)",
    },
    # VEO 1010/1310/610: 18 um @ 1280x960 (NOT 20)
    "Phantom VEO 1010": {
        "pixel_um": 18.0,
        "note": "VERIFY official VEO 1010/1310: 18 um @ 1280x960",
    },
    "Phantom VEO 1310": {
        "pixel_um": 18.0,
        "note": "VERIFY official VEO 1310: 18 um @ 1280x960 GS",
    },
    "Phantom VEO 610": {
        "pixel_um": 18.0,
        "note": "VERIFY VEO 610 same 1.2MP/18 um family as 1010",
    },
    # S991 streaming 4K: 6.75 um (NOT 12); fix res
    "Phantom S991": {
        "pixel_um": 6.75,
        "res_w": 4096,
        "res_h": 2304,
        "res_text": "4096x2304",
        "sensor": "VR 9.4MP Custom CMOS",
        "note": "VERIFY official S991: 6.75 um 4K class (was 12 + wrong res)",
    },
    # Confirmed OK — re-tag source for audit trail
    "Phantom Flex4K": {
        "pixel_um": 6.75,
        "note": "VERIFY Flex4K datasheet 6.75 um OK",
    },
    "Phantom Flex4K GS": {
        "pixel_um": 6.75,
        "note": "VERIFY Flex4K-GS 6.75 um OK",
    },
    "Phantom VEO4K 590": {
        "pixel_um": 6.75,
        "note": "VERIFY VEO4K family datasheet 6.75 um OK",
    },
    "Phantom VEO4K 990": {
        "pixel_um": 6.75,
        "note": "VERIFY VEO4K family datasheet 6.75 um OK",
    },
    "Phantom VEO4K PL-RLS": {
        "pixel_um": 6.75,
        "note": "VERIFY VEO4K-PL 6.75 um OK",
    },
    "Phantom S641": {
        "pixel_um": 10.0,
        "note": "VERIFY S641 datasheet 10 um @ 2560x1600 OK",
    },
    "Phantom S711": {
        "pixel_um": 20.0,
        "note": "VERIFY S711 datasheet 20 um OK",
    },
    "Phantom Miro C211": {
        "pixel_um": 5.6,
        "note": "VERIFY Miro C211 datasheet 5.6 um OK",
    },
    "Phantom Miro C321": {
        "pixel_um": 10.0,
        "note": "VERIFY Miro C321 official 10 um OK",
    },
    "Phantom Miro N5": {
        "pixel_um": 10.0,
        "note": "VERIFY Miro N5 HD class 10 um (peer C321)",
    },
    "Phantom TMX 5010": {
        "pixel_um": 18.5,
        "note": "VERIFY TMX official BSI 18.5 um OK",
    },
    "Phantom TMX 6410": {
        "pixel_um": 18.5,
        "note": "VERIFY TMX official BSI 18.5 um OK",
    },
    "Phantom TMX 7510": {
        "pixel_um": 18.5,
        "note": "VERIFY TMX 7510 official 18.5 um OK",
    },
    "Phantom VEO 710": {
        "pixel_um": 20.0,
        "note": "VERIFY VEO 710 family datasheet 20 um OK",
    },
    "Phantom VEO 440": {
        "pixel_um": 10.0,
        "note": "VERIFY VEO 440 family 10 um @ 2560x1600 OK",
    },
    "Phantom VEO 640": {
        "pixel_um": 10.0,
        "note": "VERIFY VEO 640 family 10 um OK",
    },
    "Phantom VEO-E 310L": {
        "pixel_um": 20.0,
        "res_w": 1280,
        "res_h": 800,
        "res_text": "1280x800",
        "note": "VERIFY VEO-E 310L datasheet 20 um OK",
    },
    "Phantom VEO-E 340L": {
        "pixel_um": 10.0,
        "res_w": 2560,
        "res_h": 1600,
        "res_text": "2560x1600",
        "note": "VERIFY VEO-E 340L datasheet 10 um @ 2560x1600 OK",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        if m not in FIXES:
            continue
        patch = copy.deepcopy(FIXES[m])
        old = r.get("pixel_um")
        note = patch.pop("note", None)
        for k, v in patch.items():
            r[k] = v
        if note:
            prev = r.get("remark") or ""
            tag = f"pixel_verify: {old} -> {r.get('pixel_um')}; {note}"
            if "pixel_verify" not in prev:
                r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        flag = "FIX" if old != r.get("pixel_um") else "OK"
        print(f"  [{flag}] {m}: {old} -> {r.get('pixel_um')}")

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
    print(f"[done] verified={n}")


if __name__ == "__main__":
    main()
