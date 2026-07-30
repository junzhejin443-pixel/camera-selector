"""Fill Photometrics Iris 9/15 missing fps from official Iris user manual.

PCIe: 32 fps full frame (Iris 9 & 15)
USB3: Iris 9 = 16 fps; Iris 15 = 10.5 fps
Also fix Iris 15 PCIe resolution typo (1318x2965 → 5056x2960 class).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "photometrics_cameras.json"

FIXES: dict[str, dict] = {
    "Iris 15 (PCIe)": {
        "fps": 32.0,
        "fps_text": "32 fps full frame @ PCIe 16-bit (manual); marketing often ~30 fps",
        "data_source_fps": "official_iris_user_manual",
        "res_w": 5056,
        "res_h": 2960,
        "res_text": "5056x2960",
        "mp": 15.0,
        "pixel_um": 4.25,
        "note": "Iris Manual: max 32fps PCIe (Iris 9 and 15); fix res from bad 1318x2965",
    },
    "Iris 15 (USB 3.0)": {
        "fps": 10.5,
        "fps_text": "10.5 fps full frame @ USB3 (manual)",
        "data_source_fps": "official_iris_user_manual",
        "res_w": 5056,
        "res_h": 2960,
        "res_text": "5056x2960",
        "mp": 15.0,
        "pixel_um": 4.25,
        "note": "Iris Manual: 10.5 fps Iris 15 USB full frame",
    },
    "Iris 9 (PCIe)": {
        "fps": 32.0,
        "fps_text": "32 fps full frame @ PCIe 16-bit (manual); marketing ~30 fps",
        "data_source_fps": "official_iris_user_manual",
        "res_w": 2960,
        "res_h": 2960,
        "res_text": "2960x2960",
        "mp": 8.76,
        "pixel_um": 4.25,
        "note": "Iris Manual: max 32fps PCIe Iris 9; datasheet marketing 30 fps full frame",
    },
    "Iris 9 (USB 3.0)": {
        "fps": 16.0,
        "fps_text": "16 fps full frame @ USB3 (manual)",
        "data_source_fps": "official_iris_user_manual",
        "res_w": 2960,
        "res_h": 2960,
        "res_text": "2960x2960",
        "mp": 8.76,
        "pixel_um": 4.25,
        "note": "Iris Manual: 16 fps Iris 9 USB full frame",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        patch = FIXES.get(m)
        if not patch:
            continue
        old = r.get("fps")
        for k, v in patch.items():
            if k == "note":
                continue
            r[k] = v
        prev = r.get("remark") or ""
        note = patch["note"]
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | fps_fill: {old} -> {r['fps']}; {note}".strip(" |")
        n += 1
        print(f"{m}: {old} -> {r['fps']} res={r['res_w']}x{r['res_h']}")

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
    print(f"[done] filled={n} wrote {PATH}")


if __name__ == "__main__":
    main()
