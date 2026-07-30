"""Fill Imperx pixel_um from sensor_library + official chip datasheets."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "scrapers" / "storage" / "clean" / "imperx_cameras.json"
LIB = ROOT / "scrapers" / "storage" / "clean" / "sensor_library.json"

# Official ON Semi / Kodak TrueSense KAI family (µm)
KAI_PIXEL: dict[str, float] = {
    "KAI01050": 5.5,
    "KAI01150": 5.5,
    "KAI02050": 5.5,
    "KAI02150": 5.5,
    "KAI04050": 5.5,
    "KAI08050": 5.5,
    "KAI16000": 7.4,
    "KAI16050": 5.5,
    "KAI16070": 7.4,
}


def norm_sensor(s: str) -> str:
    s = (s or "").strip().upper()
    # strip parenthetical notes
    s = re.sub(r"\s*\(.*?\)\s*", "", s)
    s = s.replace("-", "").replace(" ", "")
    return s


def build_map() -> dict[str, float]:
    m: dict[str, float] = {}
    lib = json.loads(LIB.read_text(encoding="utf-8"))
    for e in lib:
        s = norm_sensor(e.get("sensor") or e.get("sensor_key") or "")
        px = e.get("pixel_um")
        if not s or px in (None, ""):
            continue
        try:
            m[s] = float(px)
        except (TypeError, ValueError):
            continue
    for s, px in KAI_PIXEL.items():
        m[s] = px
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
        raw = r.get("sensor") or ""
        key = norm_sensor(raw)
        # try raw uppercase first (IMX265 style), then stripped KAI
        target = sens_map.get(key) or sens_map.get(raw.strip().upper())
        if target is None:
            # try without spaces/hyphens only
            still.append(f"{r.get('model')} [{raw}]")
            continue
        r["pixel_um"] = target
        prev = r.get("remark") or ""
        if "pixel_fill" not in prev:
            r["remark"] = (
                f"{prev} | pixel_fill: {old} -> {target}; sensor {raw} official/library"
            ).strip(" |")
        filled += 1
        by[key or raw] = by.get(key or raw, 0) + 1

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
    for s, n in sorted(by.items(), key=lambda x: (-x[1], x[0])):
        print(f"  {n:3d}  {s} -> {sens_map.get(s)}")
    print(f"[done] filled={filled} still_empty={len(still)}")
    for m in still[:20]:
        print("  STILL", m)


if __name__ == "__main__":
    main()
