"""Fill Adimec missing pixel_um from official product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "adimec_cameras.json"
)

FIXES: dict[str, dict] = {
    "N-5A100/CXP": {
        "pixel_um": 4.8,
        "sensor": "PYTHON5000",
        "res_w": 2592,
        "res_h": 2048,
        "res_text": "2592x2048",
        "note": "Adimec Norite N-5A100 official: OnSemi PYTHON5k, 4.8 um @ 2592x2048",
    },
    "Q-16A150/CXP": {
        "pixel_um": 2.74,
        "sensor": "IMX532",
        "res_w": 5328,
        "res_h": 3040,
        "res_text": "5328x3040",
        "note": "Adimec Q-16A150 with Sony IMX532 official 2.74 um (same class as Q-16A140)",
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
        print(f"  {m}: {old} -> {r.get('pixel_um')} ({r.get('sensor')})")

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
