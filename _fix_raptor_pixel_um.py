"""Fill Raptor Photonics missing pixel_um from official product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "raptor_cameras.json"
)

FIXES: dict[str, dict] = {
    "Owl 320 HS": {
        "pixel_um": 30.0,
        "sensor": "InGaAs FPA",
        "res_w": 320,
        "res_h": 256,
        "res_text": "320x256",
        "note": "Raptor Owl 320 HS official 30 um x 30 um @ 320x256",
    },
    # X-ray family: e2v CCD4240 2048@13.5 um or CCD4710 1024@13 um
    # Catalog is one row per product; store primary 13.5 (4MP class, matches Eagle 42-40)
    "Eagle XO": {
        "pixel_um": 13.5,
        "sensor": "e2v CCD4240",
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "note": "Raptor Eagle XO datasheet: 13.5 um @ 2048x2048 (also 13 um @ 1024x1024 option)",
    },
    "Eagle XV": {
        "pixel_um": 13.5,
        "sensor": "e2v CCD4240",
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "note": "Raptor Eagle XV datasheet: 13.5 um @ 2048x2048 (also 13 um @ 1024x1024 option)",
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
            if k in ("res_w", "res_h", "res_text") and r.get(k) not in (None, ""):
                continue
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
