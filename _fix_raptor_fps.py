"""Fill Raptor missing fps from official product pages / datasheets.

Policy:
  - fps = official full-frame max (Hz treated as fps)
  - fps_est only when no published full-frame rate (Eagle readout-rate estimate)
  - Eagle XO/XV are multi-sensor platforms without a single published full-frame rate → leave empty
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "raptor_cameras.json"

# model exact match -> patch
UPDATES: dict[str, dict] = {
    # ---- official fps ----
    "Hawk 252": {
        "fps": 25.0,
        "fps_text": "25 Hz full frame (datasheet)",
        "data_source_fps": "official_hawk252_datasheet",
        "note": "https://www.raptorphotonics.com/wp-content/uploads/2022/03/Hawk-252-A4.pdf Frame Rate 25Hz",
    },
    "Owl 320 HS": {
        "fps": 349.0,
        "fps_text": "up to 349 Hz full frame; ROI to kHz",
        "data_source_fps": "official_owl320hs_product_page",
        "note": "https://www.raptorphotonics.com/products/owl-320-hs/ up to 349Hz full frame",
    },
    "Owl 640 II": {
        "fps": 120.0,
        "fps_text": "up to 120 Hz",
        "data_source_fps": "official_owl640ii_product_page",
        "note": "https://www.raptorphotonics.com/products/owl-640-ii/ run up to 120Hz",
    },
    "Owl 640 M": {
        "fps": 120.0,
        "fps_text": "up to 120 Hz (Owl 640 Mini class datasheet)",
        "data_source_fps": "official_owl640m_datasheet_class",
        "note": "Owl 640 M / Mini family datasheets: Frame rate up to 120Hz",
    },
    "Owl 640 N": {
        "fps": 120.0,
        "fps_text": "up to 120 Hz",
        "data_source_fps": "official_owl640n_product_page",
        "note": "https://www.raptorphotonics.com/products/owl-640-n/ frame rates up to 120Hz",
    },
    "Owl 640 T": {
        "fps": 60.0,
        "fps_text": "10–60 Hz (max 60)",
        "data_source_fps": "official_owl640t_product_page",
        "note": "https://www.raptorphotonics.com/products/owl-640-t/ runs from 10 to 60Hz",
    },
    "Owl 640 A": {
        "fps": 30.0,
        "fps_text": "CCIR 25 Hz / EIA 30 Hz analog video (store max EIA)",
        "data_source_fps": "official_owl640a_product_page",
        "note": "https://www.raptorphotonics.com/products/owl-640-a/ CCIR(25Hz) and EIA(30Hz)",
    },
    "Owl 640P": {
        "fps": 340.0,
        "fps_text": "up to 340 Hz",
        "data_source_fps": "official_owl640p_product_page",
        "note": "https://www.raptorphotonics.com/products/owl-640p/ up to 340Hz",
    },
    "Ninox 640 II": {
        "fps": 120.0,
        "fps_text": "up to 120 Hz",
        "data_source_fps": "official_ninox640ii_product_page",
        "note": "https://www.raptorphotonics.com/products/ninox-640-ii/ up to 120Hz",
    },
    "Ninox 1280": {
        "fps": 60.0,
        "fps_text": "10–60 Hz (max 60 full frame)",
        "data_source_fps": "official_ninox1280_product_page",
        "note": "https://www.raptorphotonics.com/products/ninox-1280/ 10Hz up to 60Hz",
    },
    "Ninox 640 SU": {
        "fps": 98.0,
        "fps_text": "98 Hz full frame",
        "data_source_fps": "official_ninox640su_datasheet",
        "note": "https://www.raptorphotonics.com/wp-content/uploads/2019/01/Ninox-640-SU.pdf Frame Rate 98Hz",
    },
    "Kestrel 640 eSWIR": {
        "fps": 300.0,
        "fps_text": "300 Hz full resolution",
        "data_source_fps": "official_kestrel_eswir_datasheet",
        "note": "https://www.raptorphotonics.com/wp-content/uploads/2026/04/eSWIR-Kestrel.pdf Frame Rate 300Hz Full Resolution",
    },
    # ---- Eagle CCD: no published full-frame Hz; estimate from dual 2 MHz readout ----
    # CCD42-40 2048x2048 dual-port ≈ 2*2e6/(2048*2048) ≈ 0.95 fps
    "Eagle 42-40": {
        "fps_est": 0.95,
        "fps_text": "est ~0.95 fps @ 2 MHz dual readout (datasheet lists 75 kHz / 2 MHz rates, no frame-rate row)",
        "fps_est_source": "readout_rate_2MHz_dual_port_est",
        "note": "Eagle 42-40 datasheet: dual readout 75kHz & 2MHz; full-frame est 2*2e6/(2048^2)",
    },
    # CCD47-10 1056x1027 dual ≈ 2*2e6/(1056*1027) ≈ 3.7 fps theoretical; manuals show ~0.4 video in long-exp UI
    # Prefer published dual 2MHz estimate rounded, mark est
    "Eagle 47-10": {
        "fps_est": 1.0,
        "fps_text": "est ~1 fps class @ 2 MHz readout (datasheet 75 kHz / 2 MHz; long-exp UI demos ~0.4 fps)",
        "fps_est_source": "readout_rate_2MHz_est_conservative",
        "note": "Eagle 47-10 datasheet dual 75kHz/2MHz; no frame-rate row — conservative est ~1 fps full frame",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    by = {r.get("model"): r for r in rows}
    n_real = n_est = 0
    for model, patch in UPDATES.items():
        r = by.get(model)
        if not r:
            print(f"WARN missing model: {model}")
            continue
        note = patch.get("note", "")
        if "fps" in patch:
            r["fps"] = patch["fps"]
            r["fps_text"] = patch.get("fps_text")
            r["data_source_fps"] = patch.get("data_source_fps")
            r.pop("fps_est", None)
            r.pop("fps_est_source", None)
            n_real += 1
            print(f"fps {model}: {patch['fps']}")
        elif "fps_est" in patch:
            r["fps_est"] = patch["fps_est"]
            r["fps_text"] = patch.get("fps_text")
            r["fps_est_source"] = patch.get("fps_est_source")
            n_est += 1
            print(f"fps_est {model}: {patch['fps_est']}")
        prev = r.get("remark") or ""
        tag = f"fps_fill: {note}"
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")

    # note XO/XV intentionally empty
    for m in ("Eagle XO", "Eagle XV"):
        r = by.get(m)
        if r:
            prev = r.get("remark") or ""
            if "fps_skip_multi_sensor" not in prev:
                r["remark"] = (
                    f"{prev} | fps_skip_multi_sensor: platform multi-resolution options; "
                    "no single full-frame fps published"
                ).strip(" |")
                print(f"skip {m}: multi-sensor platform")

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
    print(f"[done] real={n_real} est={n_est} wrote {PATH}")


if __name__ == "__main__":
    main()
