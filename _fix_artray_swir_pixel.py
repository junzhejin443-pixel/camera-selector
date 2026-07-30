"""Fill ARTRAY IMX99x SWIR pixel_um/sensor; fix mis-parsed 5x5 res on TEC models."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "artray_cameras.json"

# Sony SenSWIR standard full resolutions (public)
# IMX990: 1296x1032, IMX991: 656x520, IMX992: 2592x2056, IMX993: 1280x1024
IMX990 = {
    "sensor": "IMX990",
    "pixel_um": 5.0,
    "res_w": 1296,
    "res_h": 1032,
    "res_text": "1296x1032",
    "sensor_manufacturer": "Sony",
    "chip_vendor_guess": "Sony",
    "sensor_type": "CMOS",
    "color": "SWIR",
    "color_zh": "SWIR",
}
IMX991 = {
    "sensor": "IMX991",
    "pixel_um": 5.0,
    "res_w": 656,
    "res_h": 520,
    "res_text": "656x520",
    "sensor_manufacturer": "Sony",
    "chip_vendor_guess": "Sony",
    "sensor_type": "CMOS",
    "color": "SWIR",
    "color_zh": "SWIR",
}
IMX992 = {
    "sensor": "IMX992",
    "pixel_um": 3.45,
    "res_w": 2592,
    "res_h": 2056,
    "res_text": "2592x2056",
    "sensor_manufacturer": "Sony",
    "chip_vendor_guess": "Sony",
    "sensor_type": "CMOS",
    "color": "SWIR",
    "color_zh": "SWIR",
}
IMX993 = {
    "sensor": "IMX993",
    "pixel_um": 3.45,
    "res_w": 1280,
    "res_h": 1024,
    "res_text": "1280x1024",
    "sensor_manufacturer": "Sony",
    "chip_vendor_guess": "Sony",
    "sensor_type": "CMOS",
    "color": "SWIR",
    "color_zh": "SWIR",
}

# exact + siblings same chip
FIXES: dict[str, dict] = {
    "ARTCAM-990SWIR": {**IMX990, "note": "user/official IMX990 5um"},
    "ARTCAM-990SWIR-TEC": {**IMX990, "note": "user/official IMX990 5um; fix bad res 5x5 from pitch parse"},
    "ARTCAM-990SWIR-TEC-CL": {**IMX990, "note": "user/official IMX990 5um"},
    "ARTCAM-991SWIR": {**IMX991, "note": "user/official IMX991 5um"},
    "ARTCAM-991SWIR-TEC": {**IMX991, "note": "user/official IMX991 5um"},
    "ARTCAM-991SWIR-TEC-CL": {**IMX991, "note": "user/official IMX991 5um"},
    "ARTCAM-991SWIR-WOM": {**IMX991, "note": "user/official IMX991 5um"},
    "ARTCAM-992SWIR": {**IMX992, "note": "IMX992 3.45um (same as TEC sibling)"},
    "ARTCAM-992SWIR-TEC": {**IMX992, "note": "user/official IMX992 3.45um"},
    "ARTCAM-992SWIR-TEC-CL": {**IMX992, "note": "IMX992 3.45um"},
    "ARTCAM-993SWIR": {**IMX993, "note": "IMX993 3.45um (same as TEC sibling)"},
    "ARTCAM-993SWIR-TEC": {**IMX993, "note": "user/official IMX993 3.45um"},
    "ARTCAM-993SWIR-TEC-CL": {**IMX993, "note": "IMX993 3.45um"},
}

# HM-TD lens variants: peer pixel from base model VOx 17um already on siblings
HM_PEER = {
    "HM-TD2037T-10/X": 17.0,
    "HM-TD2037T-15/X": 17.0,
    "HM-TD2037T-25/X": 17.0,
    "HM-TD2037T-7/X": 17.0,
    "HM-TD2067T-15/X": 17.0,
    "HM-TD2067T-25/X": 17.0,
    "HM-TD2A67H1-25/Q": 17.0,
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        # 10GigE long name already has 3.45 — ensure consistent
        if m.startswith("ARTCAM-992SWIR-TEC-10GigE"):
            old = r.get("pixel_um")
            r["pixel_um"] = 3.45
            r["sensor"] = "IMX992"
            r["sensor_manufacturer"] = "Sony"
            r["chip_vendor_guess"] = "Sony"
            if not r.get("res_w"):
                r["res_w"], r["res_h"], r["res_text"] = 2592, 2056, "2592x2056"
            n += 1
            print(f"  {m}: {old} -> 3.45")
            continue

        if m in FIXES:
            patch = copy.deepcopy(FIXES[m])
            note = patch.pop("note", None)
            old_px, old_res = r.get("pixel_um"), (r.get("res_w"), r.get("res_h"))
            bad_res = (not r.get("res_w")) or float(r.get("res_w") or 0) < 100
            for k, v in patch.items():
                if k in ("res_w", "res_h", "res_text") and not bad_res:
                    continue  # keep existing good resolution
                r[k] = v
            if note:
                prev = r.get("remark") or ""
                if "pixel_fill" not in prev:
                    r["remark"] = (
                        f"{prev} | pixel_fill: {old_px}->{r.get('pixel_um')} "
                        f"res {old_res}->{r.get('res_w')}x{r.get('res_h')}; {note}"
                    ).strip(" |")
            n += 1
            print(f"  {m}: px {old_px}->{r.get('pixel_um')} res {old_res}->{r.get('res_w')}x{r.get('res_h')}")
            continue

        if m in HM_PEER and (r.get("pixel_um") in (None, "") or float(r.get("pixel_um") or 0) <= 0):
            old = r.get("pixel_um")
            r["pixel_um"] = HM_PEER[m]
            r["sensor"] = r.get("sensor") or "VOx"
            prev = r.get("remark") or ""
            if "pixel_fill" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_fill: {old}->{r['pixel_um']}; peer HM-TD base VOx 17um"
                ).strip(" |")
            n += 1
            print(f"  {m}: {old} -> {r['pixel_um']} (HM peer)")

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
    print(f"[done] updated={n}")


if __name__ == "__main__":
    main()
