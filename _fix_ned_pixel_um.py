"""Fill NED linescan pixel_um from user-provided official-style table."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "ned_linescan_cameras.json"

# model -> patch (pixel_um + optional metadata)
FIXES: dict[str, dict] = {
    "NUCLi7370AT6": {
        "pixel_um": 10.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CCD",
        "note": "RGB trilinear CCD 10x10 um",
    },
    "RCDL2K20CL": {
        "pixel_um": 14.0,  # along-line pitch; 14x7 rectangular dual-line
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "res_h": 2,
        "res_text": "2048x2",
        "note": "RGB dual-line CMOS 14x7 um (pixel_um=14 along array)",
    },
    "RCDL4K8GE": {
        "pixel_um": 7.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "res_h": 2,
        "res_text": "4096x2",
        "note": "RGB dual-line CMOS 7x7 um",
    },
    "RCDL8K70CP": {
        "pixel_um": 7.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "res_h": 2,
        "res_text": "8192x2",
        "note": "RGB dual-line CMOS 7x7 um",
    },
    "RCDL8K83CP": {
        "pixel_um": 7.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "res_h": 2,
        "res_text": "8192x2",
        "note": "RGB dual-line CMOS 7x7 um",
    },
    "RMDL8K83CP": {
        "pixel_um": 7.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "res_h": 2,
        "res_text": "8192x2",
        "note": "RGB dual-line CMOS 7x7 um",
    },
    "RMSL2K53GE": {
        "pixel_um": 14.0,
        "color": "Mono",
        "color_zh": "黑白",
        "sensor_type": "CMOS",
        "note": "Mono CMOS 14 um",
    },
    "RMSL4K76CP": {
        "pixel_um": 7.0,
        "color": "Mono",
        "color_zh": "黑白",
        "sensor_type": "CMOS",
        "note": "Mono CMOS 7 um",
    },
    "RMSL4K100CL": {
        "pixel_um": 7.0,
        "color": "Mono",
        "color_zh": "黑白",
        "sensor_type": "CMOS",
        "note": "Mono CMOS 7 um",
    },
    "RMSL4K100CP": {
        "pixel_um": 7.0,
        "color": "Mono",
        "color_zh": "黑白",
        "sensor_type": "CMOS",
        "note": "Mono CMOS 7 um",
    },
    "RMSL8K100CL": {
        "pixel_um": 7.0,
        "color": "Mono",
        "color_zh": "黑白",
        "sensor_type": "CMOS",
        "note": "Mono CMOS 7 um",
    },
    "RMSL8K100CP": {
        "pixel_um": 7.0,
        "color": "Mono",
        "color_zh": "黑白",
        "sensor_type": "CMOS",
        "note": "Mono CMOS 7 um",
    },
    "SU2020": {
        "pixel_um": 14.0,
        "note": "CCD economy ~14 um class",
    },
    "SU2025GIG": {
        "pixel_um": 14.0,
        "note": "CCD economy ~14 um class",
    },
    "SUi7440": {
        "pixel_um": 10.0,
        "note": "CCD economy ~10 um class @ ~7400 px",
    },
    "SUi7450T2": {
        "pixel_um": 10.0,
        "note": "CCD economy ~10 um class @ ~7400 px",
    },
    "XCM1040DLCT3": {
        "pixel_um": 10.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "note": "color CMOS multi-line 10 um",
    },
    "XCM2085DLCT3": {
        "pixel_um": 8.5,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "note": "color CMOS multi-line 8.5 um",
    },
    "XCM4040DLMT4": {
        "pixel_um": 10.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "note": "color CMOS multi-line 10 um",
    },
    "XCM8040SAT8": {
        "pixel_um": 10.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "note": "color CMOS multi-line 10 um",
    },
    "XCM8085DLMAT8": {
        "pixel_um": 8.5,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "note": "color CMOS multi-line 8.5 um",
    },
    "XCM16K80SAT8": {
        "pixel_um": 8.0,
        "color": "Color",
        "color_zh": "彩色",
        "sensor_type": "CMOS",
        "note": "color CMOS multi-line 8 um",
    },
}


def main() -> None:
    import copy

    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        if m not in FIXES:
            continue
        patch = copy.deepcopy(FIXES[m])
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
    print(f"[done] filled={n} wrote {PATH}")


if __name__ == "__main__":
    main()
