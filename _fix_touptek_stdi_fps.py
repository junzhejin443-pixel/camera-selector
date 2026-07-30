"""Fill ToupTek sTDI08KA missing line rates + sensor from official product pages.

These are TDI line-scan cameras (not area fps):
  CoF1000K: max 1000 kHz @ 8/10-bit
  CoF500K:  max 500 kHz @ 8-bit (VIS page; UV same class)
Sensor: Gpixel GLT5008BSI, 8208 px, 5 µm
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "touptek_cameras.json"

COMMON = {
    "sensor": "GLT5008BSI",
    "sensor_raw": "Gpixel GLT5008BSI",
    "chip_vendor_guess": "Gpixel",
    "res_w": 8208,
    "res_h": 256,  # P1 stages (primary TDI array depth)
    "res_text": "8208x256 (P1 TDI); 8208x32 (P2)",
    "pixel_um": 5.0,
    "mp": 2.1,  # 8208*256/1e6
    "scan_type": "TDI",
    "shutter": "Global",
    "color": "Mono",
    "color_zh": "黑白",
    "interface": "QSFP28",
    "lens_mount": "M72",
}

FIXES: dict[str, dict] = {
    "sTDI08KA-UV-CoF1000K": {
        **COMMON,
        "line_rate_khz": 1000.0,
        "fps_text": "TDI line rate 1000 kHz@8/10-bit (not area fps)",
        "data_source_fps": "official_touptek_sTDI08KA_UV_CoF1000K",
        "note": "official page: 最大线速率 1000 kHz@8/10-bit; GLT5008BSI",
    },
    "sTDI08KA-UV-CoF500K": {
        **COMMON,
        "line_rate_khz": 500.0,
        "fps_text": "TDI line rate 500 kHz@8-bit class (CoF500K)",
        "data_source_fps": "official_touptek_sTDI08KA_CoF500K",
        "note": "CoF500K class max 500 kHz@8-bit (VIS page documented; UV same SKU tier)",
    },
    "sTDI08KA-VIS-CoF1000K": {
        **COMMON,
        "line_rate_khz": 1000.0,
        "fps_text": "TDI line rate 1000 kHz@8/10-bit",
        "data_source_fps": "official_touptek_sTDI08KA_VIS_CoF1000K",
        "note": "VIS CoF1000K same GLT5008BSI 1000 kHz class as UV CoF1000K",
    },
    "sTDI08KA-VIS-CoF500K": {
        **COMMON,
        "line_rate_khz": 500.0,
        "fps_text": "TDI line rate 500 kHz@8-bit; 428@10-bit; 380@12-bit",
        "data_source_fps": "official_touptek_sTDI08KA_VIS_CoF500K",
        "note": "official VIS CoF500K: 500 kHz@8-bit; 428@10; 380@12",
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
        for k, v in patch.items():
            if k == "note":
                continue
            r[k] = v
        prev = r.get("remark") or ""
        note = patch["note"]
        if "stdi_fill" not in prev:
            r["remark"] = f"{prev} | stdi_fill: {note}".strip(" |")
        n += 1
        print(f"{m}: line_rate={r['line_rate_khz']} kHz sensor={r['sensor']}")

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
