"""Fill Toshiba Teli pixel_um from Sony Pregius S official chip specs."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "teli_cameras.json"

# All empty Teli F-U10 models use Sony Pregius S 4th gen (2.74 µm)
# Official Sony unit cell size for IMX530/531/532/535/536/537 family.
SENSOR_PIXEL: dict[str, dict] = {
    "IMX530": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX530 official 2.74 um",
    },
    "IMX531": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX531 official 2.74 um",
    },
    "IMX532": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX532 official 2.74 um",
    },
    "IMX535": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX535 official 2.74 um",
    },
    "IMX536": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX536 official 2.74 um",
    },
    "IMX537": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX537 official 2.74 um",
    },
}

# Optional resolution from sensor_library / common active pixels
SENSOR_RES: dict[str, tuple[int, int]] = {
    "IMX530": (5328, 4608),  # 24.5 MP (catalog often 5328; lib 5312)
    "IMX531": (4512, 4512),  # 20.4 MP
    "IMX532": (5328, 3040),  # 16.2 MP
    "IMX535": (4128, 3008),  # 12.3 MP
    "IMX536": (2856, 2848),  # 8.1 MP
    "IMX537": (2472, 2064),  # 5.1 MP
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        sens = (r.get("sensor") or "").strip().upper()
        if sens not in SENSOR_PIXEL:
            continue
        old = r.get("pixel_um")
        empty = old in (None, "") or (
            isinstance(old, (int, float)) and float(old) <= 0
        )
        if not empty:
            continue
        patch = copy.deepcopy(SENSOR_PIXEL[sens])
        note = patch.pop("note", None)
        for k, v in patch.items():
            r[k] = v
        # fill missing resolution when absent
        if not r.get("res_w") or not r.get("res_h"):
            rw, rh = SENSOR_RES[sens]
            r["res_w"] = rw
            r["res_h"] = rh
            r["res_text"] = f"{rw}x{rh}"
        if r.get("chip_vendor_guess") in (None, "", "Unknown"):
            r["chip_vendor_guess"] = "Sony"
        if note:
            prev = r.get("remark") or ""
            if "pixel_fill" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_fill: {old} -> {r.get('pixel_um')}; {note}"
                ).strip(" |")
        n += 1
        print(f"  {r.get('model')}: {old} -> {r.get('pixel_um')} ({sens})")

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
