"""Fill OPT pixel_um from sensor_library + official chip / OPT product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "scrapers" / "storage" / "clean" / "opt_cameras.json"
LIB = ROOT / "scrapers" / "storage" / "clean" / "sensor_library.json"

# Official extras / corrections
OFFICIAL: dict[str, float] = {
    "GMAX3269": 3.2,  # mis-scrape of GMAX3249; OPT page 3.2 um
    "GMAX3249": 3.2,
    "GMAX3265": 3.2,
    "GMAX0505": 2.5,
    "IMX411": 3.76,
    "IMX461": 3.76,
    "IMX990": 5.0,
    "IMX991": 5.0,
    "IMX992": 3.45,
    "IMX993": 3.45,
}

# Mis-tagged "G12242-0707W" SWIR series → real sensors by resolution (OPT product pages)
G12242_FIX: dict[tuple[int, int], tuple[float, str, str]] = {
    # (res_w, res_h): (pixel_um, sensor, note)
    (640, 512): (5.0, "IMX991", "OPT-CM1-S003 product page IMX991 5 um (was mis-tagged G12242)"),
    (1280, 1024): (5.0, "IMX990", "SWIR 1.3MP class IMX990 5 um (was mis-tagged G12242)"),
    (2048, 1536): (3.45, "IMX993", "SWIR ~3MP class IMX993 3.45 um (was mis-tagged G12242)"),
    (2560, 2048): (3.45, "IMX992", "OPT-CM1-S050 product page IMX992 3.45 um"),
}


def build_map() -> dict[str, float]:
    m: dict[str, float] = {}
    lib = json.loads(LIB.read_text(encoding="utf-8"))
    for e in lib:
        s = (e.get("sensor") or e.get("sensor_key") or "").strip().upper()
        px = e.get("pixel_um")
        if not s or px in (None, ""):
            continue
        try:
            m[s] = float(px)
        except (TypeError, ValueError):
            continue
    for s, px in OFFICIAL.items():
        m[s.upper()] = float(px)
    return m


def main() -> None:
    sens_map = build_map()
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    filled = 0
    by: dict[str, int] = {}
    still: list[str] = []

    for r in rows:
        old = r.get("pixel_um")
        empty = old in (None, "") or (
            isinstance(old, (int, float)) and float(old) <= 0
        )
        if not empty:
            continue

        sens = (r.get("sensor") or "").strip().upper()
        rw = int(r.get("res_w") or 0)
        rh = int(r.get("res_h") or 0)
        note = ""
        target = None

        # special: wrong G12242 tags on SWIR CM1/CC1
        if "G12242" in sens and (rw, rh) in G12242_FIX:
            target, new_sens, note = G12242_FIX[(rw, rh)]
            r["sensor"] = new_sens
            r["chip_vendor_guess"] = "Sony"
        elif sens in ("GMAX3269",):
            target = 3.2
            r["sensor"] = "GMAX3249"
            note = "OPT product page GMAX3249 3.2 um (was mis-tagged GMAX3269)"
        else:
            target = sens_map.get(sens)
            if target is not None:
                note = f"sensor_library/official {sens} {target} um"

        if target is None:
            still.append(f"{r.get('model')} [{sens} {rw}x{rh}]")
            continue

        r["pixel_um"] = target
        prev = r.get("remark") or ""
        if "pixel_fill" not in prev:
            r["remark"] = (
                f"{prev} | pixel_fill: {old} -> {target}; {note}"
            ).strip(" |")
        filled += 1
        key = r.get("sensor") or sens
        by[key] = by.get(key, 0) + 1
        print(f"  {r.get('model')}: {old} -> {target} ({r.get('sensor')})")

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

    print("[by sensor]")
    for s, n in sorted(by.items(), key=lambda x: (-x[1], x[0]))[:25]:
        print(f"  {n:3d}  {s}")
    print(f"[done] filled={filled} still_empty={still}")


if __name__ == "__main__":
    main()
