"""Fill Teledyne DALSA missing pixel_um for 8k Super-Resolution models."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "dalsa_linescan_cameras.json"
)

# Linea Lite / Tetra 8k Super Resolution: two 4k x 7 µm rows with ½-pixel offset
# → effective 8k @ 3.5 µm (official Teledyne / datasheets)
FIXES: dict[str, dict] = {
    "GM-08K02S-00-A": {
        "pixel_um": 3.5,
        "sensor": "Teledyne DALSA CMOS SR",
        "note": "Linea Lite 8k Super Resolution L2-GM-08K02S: effective 3.5 um (native 7 um dual-row)",
    },
    "TL-GM-08K07S-00": {
        "pixel_um": 3.5,
        "sensor": "Teledyne DALSA CMOS SR",
        "note": "Tetra TL-GM-08K07S official 3.5 um effective @ 8192 SR mode",
    },
    "TL-GM-08k08S-00": {
        "pixel_um": 3.5,
        "sensor": "Teledyne DALSA CMOS SR",
        "note": "Tetra TL-GM-08k08S same 8k Super Resolution class 3.5 um effective",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        if m not in FIXES:
            continue
        patch = dict(FIXES[m])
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
