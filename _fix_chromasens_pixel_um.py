"""Fill Chromasens pixel_um from official Allied Vision / Chromasens docs.

Note: 3DPIXA model names like '10µm' / '200µm' are optical resolution (FOV),
NOT silicon pixel pitch. Sensor pixel is listed separately in datasheets.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "chromasens_linescan_cameras.json"
)

# Official sensor pixel pitch (docs-linescan.alliedvision.com)
FIXES: dict[str, dict] = {
    # 3DPIXA evo compact — all share CMOS 5.6 µm; name µm = optical res
    "3DPIXA evo compact 8µm CXP": {
        "pixel_um": 5.6,
        "res_w": 4500,
        "res_h": 1,
        "res_text": "4500x1",
        "note": "AV docs 3DPIXA evo compact: sensor 5.6 um (8 um = optical res, FOV 36 mm)",
    },
    "3DPIXA evo compact 10µm CXP": {
        "pixel_um": 5.6,
        "res_w": 5600,
        "res_h": 1,
        "res_text": "5600x1",
        "note": "AV docs 3DPIXA evo compact: sensor 5.6 um (10 um = optical res, FOV 56 mm)",
    },
    "3DPIXA evo compact 12µm CXP": {
        "pixel_um": 5.6,
        "res_w": 6250,
        "res_h": 1,
        "res_text": "6250x1",
        "note": "AV docs 3DPIXA evo compact: sensor 5.6 um (12 um = optical res, FOV 75 mm)",
    },
    # 3DPIXA pro dual — all share CCD 10 µm; name µm = optical res
    "3DPIXA pro dual 5µm HR": {
        "pixel_um": 10.0,
        "res_w": 7000,
        "res_h": 1,
        "res_text": "7000x1",
        "note": "AV docs 3DPIXA pro dual: sensor 10 um (5 um = optical res FOV 35 mm)",
    },
    "3DPIXA pro dual 200µm": {
        "pixel_um": 10.0,
        "res_w": 7000,
        "res_h": 1,
        "res_text": "7000x1",
        "note": "AV docs 3DPIXA pro dual: sensor 10 um (200 um = optical res FOV 1400 mm)",
    },
    "3DPIXA pro dual 615µm": {
        "pixel_um": 10.0,
        "res_w": 7154,
        "res_h": 1,
        "res_text": "7154x1",
        "note": "AV docs 3DPIXA pro dual: sensor 10 um (615 um = optical res FOV 4400 mm)",
    },
    "3DPIXA wave dual": {
        "pixel_um": 5.6,
        "res_w": 15000,
        "res_h": 1,
        "res_text": "15000x1",
        "note": "AV docs 3DPIXA wave dual: sensor 5.6 um (e.g. 30 um optical / 15000 px)",
    },
    # allPIXA evo 10k DXGE Color missing; mono sibling already 5.6
    "allPIXA evo 10k DXGE Color": {
        "pixel_um": 5.6,
        "note": "AV docs allPIXA evo 10k DXGE: 5.6 um x 5.6 um (same as Mono / CXP Color)",
    },
    # chromaPIXA — trilinear CCD 10 µm (same class as allPIXA pro)
    "chromaPIXA 4k": {
        "pixel_um": 10.0,
        "note": "AV docs chromaPIXA 4k: pixel size 10 um x 10 um",
    },
    "chromaPIXA 7.3k": {
        "pixel_um": 10.0,
        "note": "AV/Chromasens chromaPIXA 7.3k: active pixel 10 um x 10 um",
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
            # only fill res when missing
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
