"""Fill IDT Os4/Os7/Os10 missing full-resolution fps from published Os series specs."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "idt_cameras.json"

# Full-frame max rates (not crop/ROI max)
FIXES: dict[str, dict] = {
    "Os4": {
        "fps": 6000.0,
        "max_fps": 330000.0,
        "fps_text": "6000 fps @ 1024x1024 full frame; max ~330000 fps ROI",
        "data_source_fps": "official_idt_os_series_specs",
        "res_w": 1024,
        "res_h": 1024,
        "res_text": "1024x1024",
        "mp": 1.05,
        "note": "IDT Os series: Os4 up to 6000 fps (1024x1024), max ~330000 fps",
    },
    "Os7": {
        "fps": 4200.0,
        "max_fps": 136000.0,
        "fps_text": "4200 fps @ 1920x1280 full frame; max ~136000 fps ROI",
        "data_source_fps": "official_idt_os_series_specs",
        "res_w": 1920,
        "res_h": 1280,
        "res_text": "1920x1280",
        "mp": 2.46,
        "note": "IDT Os series: Os7 up to 4200 fps (1920x1280/HD), max ~136000 fps",
    },
    "Os10 UHD": {
        "fps": 1000.0,
        "max_fps": 90000.0,
        "fps_text": "1000 fps @ 4K-class full frame (3840x2400); higher with ROI",
        "data_source_fps": "official_idt_os10_datasheet",
        "res_w": 3840,
        "res_h": 2400,
        "res_text": "3840x2400",
        "mp": 9.22,
        "note": "IDT Os10: up to 1000 fps at 4K; datasheet wide bus compact Os10",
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
        print(f"{m}: {old} -> {r['fps']} (max_fps={r.get('max_fps')})")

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
