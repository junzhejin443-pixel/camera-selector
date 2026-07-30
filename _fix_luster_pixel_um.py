"""Fill 凌云光 (Luster) pixel_um from official chip / product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "luster_cameras.json"
)

FIXES: dict[str, dict] = {
    "LBAS-10G650-17C-M58-01": {
        "pixel_um": 3.2,
        "note": "Gpixel GMAX3265 official 3.2 um @ 9344x7000",
    },
    "LBAS-10G650-17M-M58-01": {
        "pixel_um": 3.2,
        "note": "Gpixel GMAX3265 official 3.2 um @ 9344x7000",
    },
    "SH6-504系列": {
        "pixel_um": 9.0,
        "sensor": "Custom CMOS",
        "note": "Luster/SinceVision SH6-504 product page: cell size 9 um @ 2560x2016",
    },
    "ST3000-GE13-60M-08/12/16": {
        "pixel_um": 3.45,
        "note": "Sony IMX273 official 3.45 um (ROI 1216x1024 of full sensor)",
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
