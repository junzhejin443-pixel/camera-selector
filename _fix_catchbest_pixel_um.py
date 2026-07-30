"""Fill CatchBEST pixel_um from Sony official chip specs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "catchbest_cameras.json"
)

# Sony official unit cell sizes
SENSOR: dict[str, dict] = {
    "IMX287": {
        "pixel_um": 6.9,
        "res_w": 728,
        "res_h": 544,
        "note": "Sony IMX287 official 6.9 um",
    },
    "IMX273": {
        "pixel_um": 3.45,
        "res_w": 1456,
        "res_h": 1088,
        "note": "Sony IMX273 official 3.45 um",
    },
    "IMX545": {
        "pixel_um": 2.74,
        "res_w": 4128,
        "res_h": 3008,
        "note": "Sony Pregius S IMX545 official 2.74 um",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        sens = (r.get("sensor") or "").strip().upper()
        if sens not in SENSOR:
            continue
        old = r.get("pixel_um")
        empty = old in (None, "") or (
            isinstance(old, (int, float)) and float(old) <= 0
        )
        if not empty:
            continue
        patch = dict(SENSOR[sens])
        note = patch.pop("note", None)
        for k, v in patch.items():
            if k in ("res_w", "res_h") and r.get(k) not in (None, ""):
                continue
            r[k] = v
        if not r.get("res_text") and r.get("res_w") and r.get("res_h"):
            r["res_text"] = f"{r['res_w']}x{r['res_h']}"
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
