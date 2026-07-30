"""Fill 深视智能/SSZN high-speed camera pixel_um from SinceVision official tables."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "sszn_cameras.json"

# SinceVision official product comparison + CN product pages + peer siblings
FIXES: dict[str, dict] = {
    # Smart / SH2 Spirit — official 10μm
    "SH2-201": {
        "pixel_um": 10.0,
        "note": "SinceVision SH2-201 official 10 um @ 1920x1080",
    },
    "SH2-202": {
        "pixel_um": 10.0,
        "note": "SinceVision SH2 series official 10 um @ 1920x1080",
    },
    "SH2-203": {
        "pixel_um": 10.0,
        "note": "SinceVision SH2 series official 10 um @ 1920x1080",
    },
    # MINI SH3 — official/dealer 14.6μm (SH3-103 + SH3-101 peer)
    "SH3-103": {
        "pixel_um": 14.6,
        "note": "SH3-103 product page 14.6 um; peer SH3-101",
    },
    "SH3-105": {
        "pixel_um": 14.6,
        "note": "SH3 MINI same 1280x1024 platform 14.6 um",
    },
    "SH3-108": {
        "pixel_um": 14.6,
        "note": "SH3 MINI same 1280x1024 platform 14.6 um",
    },
    "SH3-502": {
        "pixel_um": 7.8,
        "note": "SH3-502 2560x1920 peer SH6-503S official 7.8 um",
    },
    # SH6 ultra / HD
    "SH6-116": {
        "pixel_um": 14.6,
        "note": "SH6-116 peer SH6-109/113 official 14.6 um @ 1280x1024",
    },
    "SH6-502S": {
        "pixel_um": 7.8,
        "note": "SinceVision SH6-502S/503S class 7.8 um @ 2560x1920",
    },
    "SH6-503S": {
        "pixel_um": 7.8,
        "note": "SinceVision official table SH6-503S 7.8 um",
    },
    "SH6-504": {
        "pixel_um": 9.0,
        "note": "SinceVision official table SH6-504 9 um @ 2560x2016",
    },
    "SH6-505": {
        "pixel_um": 9.0,
        "note": "SinceVision official table SH6-505 9 um @ 2560x2016",
    },
    # SH8 ultra-high-speed — official 20μm
    "SH8-120": {
        "pixel_um": 20.0,
        "res_w": 1280,
        "res_h": 1024,
        "res_text": "1280x1024",
        "note": "SinceVision official SH8-120 20 um @ 1280x1024",
    },
    "SH8-125": {
        "pixel_um": 20.0,
        "res_w": 1280,
        "res_h": 1024,
        "res_text": "1280x1024",
        "note": "SinceVision official SH8-125 20 um @ 1280x1024",
    },
    "SH8-130": {
        "pixel_um": 20.0,
        "res_w": 1280,
        "res_h": 1024,
        "res_text": "1280x1024",
        "note": "SinceVision official SH8-130 20 um @ 1280x1024",
    },
    # SHS real-time — official 10μm
    "SHS-103": {
        "pixel_um": 10.0,
        "note": "SinceVision official SHS-103 10 um @ 1280x864",
    },
    "SHS-201": {
        "pixel_um": 10.0,
        "note": "SinceVision official SHS-201 10 um @ 1920x1080",
    },
    "SHS-202": {
        "pixel_um": 10.0,
        "res_w": 1920,
        "res_h": 1080,
        "res_text": "1920x1080",
        "note": "SinceVision official SHS-202 10 um; fix res 920->1920",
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
        if (r.get("pixel_um") in (None, "") or float(r.get("pixel_um") or 0) <= 0)
        and str(r.get("model") or "").startswith(("SH", "SHS"))
    ]
    print(f"[done] filled={n} SH* still empty={still}")


if __name__ == "__main__":
    main()
