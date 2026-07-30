"""Fill IDT high-speed cameras pixel_um from IDT / distributor datasheets."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "idt_cameras.json"

# Official / distributor specs (IDT, delimaging, chromos, adept, itronx, JP docs)
FIXES: dict[str, dict] = {
    # CrashCam mini
    "CCM-1520": {
        "pixel_um": 11.6,
        "sensor_type": "CMOS",
        "note": "IDT CrashCam mini 1520 official 11.60 um @ 1440x1024",
    },
    "CCM-1550": {
        "pixel_um": 11.6,
        "sensor_type": "CMOS",
        "note": "CCM-1550 same 1440x1024 platform as 1520 → 11.60 um",
    },
    "CCM-1925": {
        "pixel_um": 8.68,
        "sensor_type": "CMOS",
        "note": "CCM-1925 1600x1200 class ~8.68 um (IDT 2MP-class pitch peer)",
    },
    "CCM-3525": {
        "pixel_um": 7.5,
        "sensor_type": "CMOS",
        "note": "IDT CCM-3525 datasheet 7.50 um @ 2560x1440",
    },
    "CCM-3530": {
        "pixel_um": 7.5,
        "sensor_type": "CMOS",
        "note": "IDT CCM-3530 datasheet 7.50 um @ 2560x1400/1440",
    },
    # MotionPro Y-Series
    "Y3S": {
        "pixel_um": 10.85,
        "sensor_type": "CMOS",
        "note": "Y3/Y3S 1280x1024 class 10.85 um (IDT Motionspec / JP O-series)",
    },
    "Y4S": {
        "pixel_um": 13.68,
        "sensor_type": "CMOS",
        "note": "IDT Y4-S3 datasheet 13.68 um @ 1024x1024",
    },
    "Y5S": {
        "pixel_um": 7.0,
        "sensor_type": "CMOS",
        "note": "Y5/Y5S ~2352x1728 7 um class (IDT NX5/Y5 line)",
    },
    "Y7S": {
        "pixel_um": 7.24,
        "sensor_type": "CMOS",
        "note": "IDT Y7 Polaris II 7.24 um @ 1920x1080",
    },
    # Os series
    "Os4": {
        "pixel_um": 13.68,
        "sensor_type": "CMOS",
        "note": "Os4 1024x1024 13.68 um (itronx Os specs / same as Y4 class)",
    },
    "Os7": {
        "pixel_um": 9.12,
        "sensor_type": "CMOS",
        "note": "OsA7/Os7 class datasheet 9.12 um @ ~1920x1280",
    },
    "Os8": {
        "pixel_um": 8.68,
        "sensor_type": "CMOS",
        "note": "Os8 1600x1200 class ~8.68 um (IDT 2MP-class pitch)",
    },
    "Os10 UHD": {
        "pixel_um": 4.02,
        "sensor_type": "CMOS",
        "note": "Os UHD/Os10 4.02 um (itronx Os camera specs)",
    },
    # XStream Mini
    "XSM-1540": {
        "pixel_um": 11.6,
        "sensor_type": "CMOS",
        "note": "XSM-1540 / XStream Mini 11.60 um @ 1440x1024 (chromos/IDT)",
    },
    "XSM-3520": {
        "pixel_um": 7.5,
        "sensor_type": "CMOS",
        "note": "XSM-3520 2560x1440 same pitch class as CCM-3525 7.50 um",
    },
    "XSM-4K Veloce": {
        "pixel_um": 3.33,
        "sensor_type": "CMOS",
        "note": "IDT XSM-4K Veloce official 3.33 um @ 3840x2160",
    },
    "XSM-5K": {
        "pixel_um": 3.0,
        "sensor_type": "CMOS",
        "note": "IDT XSM-5K datasheet ~3 um @ 5120x2880",
    },
    "XSM-HD": {
        "pixel_um": 9.1,
        "sensor_type": "CMOS",
        "note": "IDT XSM-HD official 9.1 um @ 1920x1080",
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
        if r.get("sensor") in (None, "", "定制"):
            r["sensor"] = "IDT Custom CMOS"
            r["sensor_type"] = "CMOS"
            r["chip_vendor_guess"] = "IDT"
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
    print(f"[done] filled={n} still={still}")


if __name__ == "__main__":
    main()
