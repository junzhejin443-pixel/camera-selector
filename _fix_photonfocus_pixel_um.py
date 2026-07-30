"""Fill Photonfocus pixel_um from sensor_library + official product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "photonfocus_cameras.json"
)
LIB = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "sensor_library.json"
)

SENSOR_MAP: dict[str, float] = {
    "CMV4000": 5.5,
    "CMV2000": 5.5,
    "CMV2": 5.5,  # CMV2000-class high-speed variant
    "IMX174": 5.86,
    "IMX250": 3.45,
    "IMX425": 9.0,
    "PYTHON1300": 4.8,
    "PYTHON2000": 4.8,
    "PYTHON5000": 4.8,
    "GMAX0505": 2.5,
    "GMAX3265": 3.2,
    "GMAX4651": 4.6,
    "SNAKE": 15.0,  # Lynred SNAKE SW InGaAs 15 um
    "G12242-0707W": 30.0,  # 320x256 SWIR class (Photonfocus MV3-D320I)
}


def build_lib() -> dict[str, float]:
    m = dict(SENSOR_MAP)
    lib = json.loads(LIB.read_text(encoding="utf-8"))
    for e in lib:
        s = (e.get("sensor") or "").strip().upper()
        px = e.get("pixel_um")
        if not s or px in (None, ""):
            continue
        try:
            m.setdefault(s, float(px))
        except (TypeError, ValueError):
            continue
    for k, v in SENSOR_MAP.items():
        m[k.upper()] = v
    return m


def pixel_for(row: dict, sens_map: dict[str, float]) -> tuple[float | None, str]:
    sens = (row.get("sensor") or "").strip().upper()
    model = row.get("model") or ""
    rw = int(row.get("res_w") or 0)
    rh = int(row.get("res_h") or 0)

    # Photonfocus DR2-K7 family (A1024 / A1312 / A2080)
    if sens == "DR2K7":
        if rw == 1024 and rh == 1024:
            return 10.6, "Photonfocus A1024 / DR2-K7 official 10.6 um"
        if rw in (1312, 1248) or rh == 1082:
            return 8.0, "Photonfocus A1312 / DR2-K7 class 8 um"
        if rw == 2080 and rh == 2080:
            return 8.0, "Photonfocus A2080 / DR2-K7 class 8 um"
        return 10.6, "Photonfocus DR2-K7 default 10.6 um (A1024 class)"

    # UV custom sensors
    if "U-H0" in model.upper() or (sens in ("定制", "CUSTOM") and "U-H" in model.upper()):
        return 7.4, "Photonfocus UV CMOS official 7.4 um @ 1280x1024"
    if sens in ("定制", "CUSTOM") and rw == 1280 and rh == 1024:
        return 7.4, "Photonfocus UV 1280x1024 class 7.4 um"

    if sens in sens_map:
        return sens_map[sens], f"official/library {sens} {sens_map[sens]} um"
    return None, ""


def main() -> None:
    sens_map = build_lib()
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
        target, note = pixel_for(r, sens_map)
        if target is None:
            still.append(f"{r.get('model')} [{r.get('sensor')}]")
            continue
        r["pixel_um"] = target
        if r.get("sensor") in ("定制", "CUSTOM", None, ""):
            if "U-H" in str(r.get("model", "")).upper():
                r["sensor"] = "Photonfocus UV CMOS"
        prev = r.get("remark") or ""
        if "pixel_fill" not in prev:
            r["remark"] = (
                f"{prev} | pixel_fill: {old} -> {target}; {note}"
            ).strip(" |")
        filled += 1
        key = (r.get("sensor") or "?") + f"@{target}"
        by[key] = by.get(key, 0) + 1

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

    print("[by sensor@px]")
    for s, n in sorted(by.items(), key=lambda x: (-x[1], x[0]))[:20]:
        print(f"  {n:3d}  {s}")
    print(f"[done] filled={filled} still_empty={still}")


if __name__ == "__main__":
    main()
