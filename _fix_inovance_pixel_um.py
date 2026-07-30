"""Fill 汇川 (Inovance) pixel_um from Sony / Gpixel official specs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AREA = ROOT / "scrapers" / "storage" / "clean" / "inovance_cameras.json"
LINE = ROOT / "scrapers" / "storage" / "clean" / "inovance_linescan_cameras.json"

# Sony IMX304 Pregius 3.45 um; Gpixel GLT50xx BSI TDI family 5 um
SENSOR: dict[str, dict] = {
    "IMX304": {
        "pixel_um": 3.45,
        "res_w": 4112,
        "res_h": 3008,
        "note": "Sony IMX304 official 3.45 um",
    },
    "GLT5004BSI": {
        "pixel_um": 5.0,
        "note": "Gpixel GLT50xx BSI TDI family 5 um (4k sibling of GLT5008BSI)",
    },
    "GLT5008BSI": {
        "pixel_um": 5.0,
        "note": "Gpixel GLT5008BSI official 5 um x 5 um",
    },
    "GLT5016BSI": {
        "pixel_um": 5.0,
        "note": "Gpixel GLT5016BSI official 5 um x 5 um",
    },
}


def fix_file(path: Path) -> int:
    rows = json.loads(path.read_text(encoding="utf-8"))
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
        print(f"  [{path.name}] {r.get('model')}: {old} -> {r.get('pixel_um')} ({sens})")

    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    still = [
        r.get("model")
        for r in rows
        if r.get("pixel_um") in (None, "")
        or (isinstance(r.get("pixel_um"), (int, float)) and float(r["pixel_um"]) <= 0)
    ]
    print(f"  still_empty={still}")
    return n


def main() -> None:
    total = 0
    for p in (AREA, LINE):
        if p.exists():
            total += fix_file(p)
    print(f"[done] filled={total}")


if __name__ == "__main__":
    main()
