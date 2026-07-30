"""Fill Phantom pixel_um from user table + official Phantom datasheet values."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "phantom_cameras.json"

# pixel_um fills; sensor_type notes optional
FIXES: dict[str, dict] = {
    # User table + Flex4K family official 6.75 µm
    "Phantom Flex4K": {
        "pixel_um": 6.75,
        "sensor_type": "CMOS",
        "note": "Flex4K official 6.75 um @ 4096x2304",
    },
    "Phantom Flex4K GS": {
        "pixel_um": 6.75,
        "sensor_type": "CMOS",
        "shutter": "Global",
        "note": "Flex4K GS same 6.75 um sensor family, global shutter",
    },
    "Phantom VEO4K 590": {
        "pixel_um": 6.75,
        "sensor_type": "CMOS",
        "note": "VEO4K 9.4MP custom CMOS 6.75 um (same Flex4K class)",
    },
    "Phantom VEO4K 990": {
        "pixel_um": 6.75,
        "sensor_type": "CMOS",
        "note": "VEO4K 9.4MP custom CMOS 6.75 um",
    },
    "Phantom VEO4K PL-RLS": {
        "pixel_um": 6.75,
        "sensor_type": "CMOS",
        "note": "VEO4K-PL 9.4MP custom CMOS 6.75 um",
    },
    # User: 20 µm 1MP-class
    "Phantom C980J": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "user table C980J 20 um class",
    },
    "Phantom KT810": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "user/KT 1MP class 20 um",
    },
    "Phantom KT1210": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "user/KT 1MP class 20 um",
    },
    "Phantom KT1610": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "user/KT 1MP class 20 um",
    },
    # KT *40 dual-res 2560x1664 → 10 µm class (2.5MP / Forza; not 20 µm)
    "Phantom KT840": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "KT *40 2560x1664 Forza class 10 um (user listed 20 for 1MP KT only)",
    },
    "Phantom KT1240": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "KT *40 2560x1664 Forza class 10 um",
    },
    "Phantom KT1640": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "KT *40 2560x1664 Forza class 10 um",
    },
    "Phantom S711": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "user/S711 20 um @ 1280x800",
    },
    "Phantom S991": {
        "pixel_um": 12.0,
        "sensor_type": "CMOS",
        "note": "user S991 12 um class",
    },
    "Phantom S641": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "user S641 10 um class (catalog 2560x1600)",
    },
    "Phantom T2110": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "user T2110 20 um @ 1MP",
    },
    "Phantom T2410": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "user T2410 10 um class",
    },
    "Phantom T2540": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "user T2540 10 um class",
    },
    "Phantom T3610": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "user T3610 10 um class",
    },
    "Phantom T4040": {
        "pixel_um": 11.0,
        "sensor_type": "CMOS",
        "note": "user T4040 ~11 um class",
    },
    # Official Miro
    "Phantom Miro C211": {
        "pixel_um": 5.6,
        "sensor_type": "CMOS",
        "note": "Miro C211 datasheet 5.6 um",
    },
    "Phantom Miro C321": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "Miro C321 official 10 um (HD class)",
    },
    "Phantom Miro N5": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "Miro N5 HD class 10 um",
    },
    # Official TMX BSI 18.5 µm
    "Phantom TMX 5010": {
        "pixel_um": 18.5,
        "sensor_type": "CMOS",
        "note": "TMX series official BSI 18.5 um",
    },
    "Phantom TMX 6410": {
        "pixel_um": 18.5,
        "sensor_type": "CMOS",
        "note": "TMX series official BSI 18.5 um",
    },
    "Phantom TMX 7510": {
        "pixel_um": 18.5,
        "sensor_type": "CMOS",
        "note": "TMX 7510 official BSI 18.5 um",
    },
    # VEO family datasheet: 710/410 20um @1280x800; 640/440 10um @2560x1600
    "Phantom VEO 710": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "VEO 710 official 20 um @ 1280x800",
    },
    "Phantom VEO 610": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "VEO 610 1MP class 20 um",
    },
    "Phantom VEO 1010": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "VEO 1010 1.2MP class 20 um",
    },
    "Phantom VEO 1310": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "shutter": "Global",
        "note": "VEO 1310 GS 1.2MP class 20 um",
    },
    "Phantom VEO 440": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "VEO 440 official 10 um @ 2560x1600",
    },
    "Phantom VEO 640": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "VEO 640 official 10 um @ 2560x1600",
    },
    "Phantom VEO-E 310L": {
        "pixel_um": 20.0,
        "sensor_type": "CMOS",
        "note": "VEO-E 310L 1MP class 20 um",
    },
    "Phantom VEO-E 340L": {
        "pixel_um": 10.0,
        "sensor_type": "CMOS",
        "note": "VEO-E 340L 10 um class (640-family OLPF note)",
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
            if "pixel_fill" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_fill: {old} -> {r.get('pixel_um')}; {note}"
                ).strip(" |")
        n += 1
        print(f"  {m}: {old} -> {r.get('pixel_um')}")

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

    still = [
        r.get("model")
        for r in rows
        if r.get("pixel_um") in (None, "")
        or (isinstance(r.get("pixel_um"), (int, float)) and float(r["pixel_um"]) <= 0)
    ]
    print(f"[done] filled={n} still_empty={still}")


if __name__ == "__main__":
    main()
