"""Fill BlueVision BVC2951U pixel_um from official Daitron/BlueVision datasheet."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "bluevision_cameras.json"
)

# Datasheet: 640x480, image size 6.34 mm x 4.75 mm
# → 6.34/640*1000 = 9.91 um, 4.75/480*1000 = 9.90 um → 9.9 um
FIXES: dict[str, dict] = {
    "BVC2951U": {
        "pixel_um": 9.9,
        "sensor": "CMOS + NUV dual",
        "note": "BlueVision/Daitron BVC2951U datasheet: 6.34x4.75 mm @ 640x480 → 9.9 um (VIS & NUV)",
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
