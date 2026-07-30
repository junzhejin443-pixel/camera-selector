"""Fill Matrix Vision pixel_um from sensor_library + official chip datasheets."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "scrapers" / "storage" / "clean" / "matrixvision_cameras.json"
LIB = ROOT / "scrapers" / "storage" / "clean" / "sensor_library.json"

# Official chip pixels missing or wrong in library / optical fallbacks
OFFICIAL_EXTRA: dict[str, tuple[float, str]] = {
    "IMX992": (3.45, "Sony IMX992 SenSWIR unit cell 3.45 um"),
    "IMX993": (3.45, "Sony IMX993 SenSWIR unit cell 3.45 um"),
    "IMX545": (2.74, "Sony Pregius S IMX545 2.74 um"),
    "IMX902": (2.74, "Sony IMX902 2.74 um (Pregius S wide)"),
    "IMX901": (2.74, "Sony IMX901 2.74 um"),
    "MT9J003": (1.67, "OnSemi MT9J003 datasheet 1.67 um"),
    "MT9M034": (3.75, "OnSemi MT9M034 datasheet 3.75 um"),
    "MT9M021": (3.75, "OnSemi MT9M021 datasheet 3.75 um"),
    "MT9M031": (3.75, "OnSemi MT9M031 datasheet 3.75 um"),
    "AR0331": (2.2, "OnSemi/Aptina AR0331 2.2 um"),
    "EV76C661": (5.3, "Teledyne e2v EV76C661 5.3 um class"),
}

# Correct wrong optical-derived values that may already be written in clean
# (master currently invents 3.133/3.372 from wrong optical format)
FORCE_SENSOR: dict[str, float] = {
    "IMX545": 2.74,
    "MT9J003": 1.67,
    "IMX992": 3.45,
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
    for s, (px, _note) in OFFICIAL_EXTRA.items():
        m[s.upper()] = float(px)
    return m


def main() -> None:
    sens_map = build_map()
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    filled = 0
    forced = 0
    still: list[str] = []
    by_sensor: dict[str, int] = {}

    for r in rows:
        sens = (r.get("sensor") or "").strip().upper()
        old = r.get("pixel_um")
        empty = old in (None, "") or (
            isinstance(old, (int, float)) and float(old) <= 0
        )
        target = sens_map.get(sens)

        # force-correct known bad optical estimates if present
        if sens in FORCE_SENSOR and not empty:
            try:
                cur = float(old)
            except (TypeError, ValueError):
                cur = None
            official = FORCE_SENSOR[sens]
            if cur is not None and abs(cur - official) > 0.05:
                r["pixel_um"] = official
                prev = r.get("remark") or ""
                if "pixel_fill" not in prev:
                    note = OFFICIAL_EXTRA.get(sens, (official, "official"))[1]
                    r["remark"] = (
                        f"{prev} | pixel_fill: {old} -> {official}; correct optical-est; {note}"
                    ).strip(" |")
                forced += 1
                by_sensor[sens] = by_sensor.get(sens, 0) + 1
                continue

        if not empty:
            continue
        if target is None:
            still.append(f"{r.get('model')} [{sens or '?'}]")
            continue
        r["pixel_um"] = target
        note = OFFICIAL_EXTRA.get(sens, (target, "sensor_library"))[1]
        if sens not in OFFICIAL_EXTRA:
            note = f"sensor_library {sens} {target} um"
        prev = r.get("remark") or ""
        if "pixel_fill" not in prev:
            r["remark"] = (
                f"{prev} | pixel_fill: {old} -> {target}; {note}"
            ).strip(" |")
        filled += 1
        by_sensor[sens] = by_sensor.get(sens, 0) + 1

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
    for s, n in sorted(by_sensor.items(), key=lambda x: (-x[1], x[0])):
        print(f"  {n:3d}  {s} -> {sens_map.get(s)}")
    print(f"[done] filled={filled} forced_correct={forced} still_empty={len(still)}")
    for m in still[:30]:
        print("  STILL", m)


if __name__ == "__main__":
    main()
