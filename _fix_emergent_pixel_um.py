"""Fill Emergent pixel_um from Sony official + Emergent product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = (
    Path(__file__).resolve().parent
    / "scrapers"
    / "storage"
    / "clean"
    / "emergent_cameras.json"
)

FIXES: dict[str, dict] = {
    "HB-12000-SBL": {
        "pixel_um": 2.74,
        "res_w": 4128,
        "res_h": 3008,
        "note": "Sony IMX936 Pregius S official 2.74 um @ ~12.4MP",
    },
    "HB-12000-SBS": {
        "pixel_um": 5.48,
        "res_w": 4112,
        "res_h": 3088,
        "note": "Sony IMX949 official 5.48 um; Emergent HZ/HB 12MP product pages",
    },
    "HB-5000-SB": {
        "pixel_um": 2.74,
        "note": "Sony Pregius S IMX537 official 2.74 um",
    },
    "HZ-12000-SB": {
        "pixel_um": 2.74,
        "note": "Emergent HZ-12000-SB / Sony IMX926 official 2.74 um",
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
