"""Fill remaining non-linescan empty display fps (fps+fps_est both empty).

Sources prefer official product pages / datasheets; peers go to fps_est with notes.
Raptor Eagle XO/XV intentionally left empty (multi-sensor X-ray platforms).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"

# brand_file -> model -> patch
FIXES: dict[str, dict[str, dict]] = {
    "lucid_cameras.json": {
        # Event cameras: Lucid markets >10,000 fps time-resolution equivalent
        "TRT003S-EC": {
            "fps": 10000.0,
            "fps_text": ">10000 fps time-resolution equivalent (event-based EVS; not classic frame camera)",
            "data_source_fps": "official_lucid_triton2_evs",
            "note": "Lucid Triton2 EVS IMX637: >10000 fps time-resolution equivalent / 120dB DR",
        },
        "TRT009S-EC": {
            "fps": 10000.0,
            "fps_text": ">10000 fps time-resolution equivalent (event-based EVS; not classic frame camera)",
            "data_source_fps": "official_lucid_triton2_evs",
            "note": "Lucid Triton2 EVS IMX636: >10000 fps time-resolution equivalent / 120dB DR",
        },
    },
    "pco_cameras.json": {
        # DS product: >1000 double images/s @ full 1984x1808 (Excelitas / press)
        "pco.dimax 3.6 DS ST CLHS": {
            "fps": 1000.0,
            "fps_text": ">1000 double-images/s @ 1984x1808 full res (DS mode); interframe 250ns",
            "data_source_fps": "official_excelitas_dimax_ds_press",
            "note": "pco.dimax 3.6 DS ST CLHS: >1000 double images/s full res; non-DS sibling ST ~2166 fps",
        },
        # DS full-res max 74 fps; single-shutter class ~149 (edge 26)
        "pco.edge 26 DS CLHS": {
            "fps": 74.0,
            "max_fps": 149.0,
            "fps_text": "74 fps @ 5120x5120 double-shutter full res; ~149 fps single-shutter class",
            "data_source_fps": "official_excelitas_edge26_ds",
            "note": "pco.edge 26 DS CLHS: 74 fps DS full res (Excelitas); 149 fps non-DS class",
        },
    },
    "do3think_cameras.json": {
        "M2S502M-H2": {
            "fps": 8.1,
            "fps_text": "8.1 FPS @ 2592x1944 (USB2)",
            "data_source_fps": "official_do3think_product_page",
            "note": "Do3think M2S502M-H2 product page Line Rate/FPS 8.1",
        },
        "U3P520M-H": {
            "fps": 27.0,
            "fps_text": "27 FPS @ 2640x1978 (USB3)",
            "data_source_fps": "official_do3think_product_page",
            "note": "Do3think U3P520M-H product page Line Rate 27FPS",
        },
    },
    "omron_cameras.json": {
        # Official Sentech JP product table: NTSC 59.94 fps, 768x494
        "STC-630PWT": {
            "fps": 59.94,
            "fps_text": "59.94 fps NTSC @ 768x494 (analog TV format)",
            "data_source_fps": "official_sentech_stc630pwt",
            "res_w": 768,
            "res_h": 494,
            "res_text": "768x494",
            "mp": 0.38,
            "interface": "Analog NTSC",
            "note": "Sentech STC-630PWT EOL analog CCD: NTSC 59.94 fps 768x494 (official spec sheet)",
        },
        # Spec page N/A; all SB133USB ICX445 USB2 siblings = 22.4
        "STC-SB133USB-BSL": {
            "fps_est": 22.4,
            "fps_text": "22.4 fps est @ 1280x960 (peer STC-SB133USB-* USB2 ICX445)",
            "data_source_fps": "peer_omron_sb133usb_family",
            "res_w": 1280,
            "res_h": 960,
            "res_text": "1280x960",
            "mp": 1.23,
            "interface": "USB2",
            "note": "STC-SB133USB-BSL discontinued page N/A fps; peer SB133USB-BS/BL/AL all 22.4",
        },
    },
    "nip_cameras.json": {
        # Camera page lacks fps; Hamamatsu G12242-0707W sensor max 258 fps
        "PHK008M300CSW0": {
            "fps_est": 258.0,
            "fps_text": "258 fps est @ 320x256 (Hamamatsu G12242-0707W sensor max)",
            "data_source_fps": "sensor_hamamatsu_g12242_datasheet",
            "note": "NIP PAMINA QVGA PHK008M300CSW0: no camera fps published; G12242 sensor max 258 fps",
        },
    },
    "phantom_cameras.json": {
        "Phantom VEO4K PL-RLS": {
            "fps": 938.0,
            "max_fps": 64300.0,
            "fps_text": "938 fps @ 4096x2304 full; max ~64300 ROI; 1000 fps @ 4096x2160",
            "data_source_fps": "official_phantom_veo4k_pl_datasheet",
            "note": "Phantom VEO4K-PL datasheet: 938 fps @ 4096x2304; max 64300 fps",
        },
    },
    "ximea_cameras.json": {
        # Product page (prototype) omits fps; Hydra3D+ sensor rated 416 fps
        "MX004TG-TD-X2G2-FF": {
            "fps_est": 416.0,
            "fps_text": "416 fps est @ 832x600 (Teledyne Hydra3D+ sensor max; XIMEA prototype page no fps)",
            "data_source_fps": "sensor_teledyne_hydra3d_plus",
            "sensor": "Hydra3D+",
            "sensor_raw": "e2v Hydra 3D+",
            "sensor_type": "CMOS",
            "sensor_note": "ToF CMOS (Hydra3D+)",
            "color": "ToF",
            "color_zh": "ToF",
            "note": "XIMEA MX004TG prototype; fps_est from Hydra3D+ 416 fps sensor datasheet",
        },
    },
}


def apply_file(fname: str, model_map: dict[str, dict]) -> int:
    path = CLEAN / fname
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        patch = model_map.get(m)
        if not patch:
            continue
        old_fps = r.get("fps")
        old_est = r.get("fps_est")
        note = patch.pop("note", None)
        for k, v in patch.items():
            r[k] = v
        # restore note key for next models if shared mutability — rebuild from FIXES is per-call fresh
        if note:
            prev = r.get("remark") or ""
            if "fps_fill" not in prev:
                r["remark"] = f"{prev} | fps_fill: fps={old_fps}-> {r.get('fps')} est={old_est}->{r.get('fps_est')}; {note}".strip(" |")
        n += 1
        print(
            f"  {m}: fps {old_fps}->{r.get('fps')}  est {old_est}->{r.get('fps_est')}"
        )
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
    print(f"[done] {fname} filled={n}")
    return n


def main() -> None:
    total = 0
    # deep-copy patches so note pop doesn't corrupt FIXES
    import copy

    for fname, mmap in FIXES.items():
        print(f"=== {fname} ===")
        total += apply_file(fname, copy.deepcopy(mmap))
    print(f"TOTAL filled={total}")
    print("SKIP (multi-sensor platform, no single fps): Raptor Eagle XO / Eagle XV")


if __name__ == "__main__":
    main()
