"""Fill missing ARTRAY fps / fps_est from official artray.co.jp series tables.

Policy:
  - fps = official full-frame rate (prefer 8-bit max when dual listed)
  - fps_est only when official rate unavailable (peer / sensor-class estimate)
  - record provenance in data_source_fps / fps_text / fps_est_source

Sources (cached HTML under scrapers/storage/raw/artray/):
  - series_thermo.html          HM-TD* lens variants (rowspan 50fps)
  - series_99xswir-series.html  IMX990/991/992/993 family
  - series_2350swir.html        2350/2500SWIR mode tables
  - series_hd3.html + official INSTRUCTION booklet 185IMX-HD3 (60fps)
  - series_soft-X-rays.html     400SX has no fps column → peer est
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "scrapers" / "storage" / "clean" / "artray_cameras.json"

# model (exact match after normalize) -> patch
# kind: real | est
UPDATES: dict[str, dict] = {
    # ---- LWIR thermo lens variants: rowspan 50fps on artray thermo page ----
    "HM-TD2037T-10/X": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, all HM-TD2037T FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "https://artray.co.jp/en/products/thermo.html Frame Rate 50fps rowspan×5",
    },
    "HM-TD2037T-15/X": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, all HM-TD2037T FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "same family as HM-TD2037T base 50fps",
    },
    "HM-TD2037T-25/X": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, all HM-TD2037T FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "same family as HM-TD2037T base 50fps",
    },
    "HM-TD2037T-7/X": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, all HM-TD2037T FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "same family as HM-TD2037T base 50fps",
    },
    "HM-TD2067T-15/X": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, all HM-TD2067T FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "https://artray.co.jp/en/products/thermo.html Frame Rate 50fps rowspan×3",
    },
    "HM-TD2067T-25/X": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, all HM-TD2067T FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "same family as HM-TD2067T base 50fps",
    },
    "HM-TD2A67H1-25/Q": {
        "fps": 50.0,
        "fps_text": "50 fps (official thermo table rowspan, HM-TD2A67H1 FOV variants)",
        "data_source_fps": "official_artray_thermo_html",
        "clear_est": True,
        "note": "https://artray.co.jp/en/products/thermo.html Frame Rate 50fps rowspan×2",
    },
    # ---- HD3 monitor camera: official instruction booklet FRAMERATE MAX 60fps ----
    "ARTCAM-185IMX-HD3": {
        "fps": 60.0,
        "fps_text": "60 fps max (official INSTRUCTION_ARTCAM-185IMX-HD3; HD-SDI 1080p class)",
        "data_source_fps": "official_artray_185imx_hd3_manual",
        "clear_est": True,
        "note": "FRAMERATE MAX: 60fps in ARTRAY instruction booklet Ver1.00",
    },
    # ---- 2350/2500 SWIR: multi-mode table; UI uses max full-frame mode ----
    "ARTCAM-2350SWIR": {
        "fps": 320.0,
        "fps_text": (
            "max 320 fps (official); modes 30/100/150/200/250/300/320 fps "
            "with matching shutter speeds"
        ),
        "data_source_fps": "official_artray_2350swir_html",
        "clear_est": True,
        "note": "https://artray.co.jp/en/products/2350swir.html Frame Rate / Shutter Speed",
    },
    "ARTCAM-2500SWIR": {
        "fps": 320.0,
        "fps_text": (
            "max 320 fps (official); modes 100/200/300/320 fps "
            "with matching shutter speeds"
        ),
        "data_source_fps": "official_artray_2350swir_html",
        "clear_est": True,
        "note": "same page as 2350SWIR; 1000–2500 nm variant",
    },
    # ---- 99x SWIR series: official Frame Rate col, 8-bit primary ----
    # IMX992 family: 67fps 8bit / 33.5fps 12bit (USB3/GigE/CL); 10GigE has 131 already filled
    "ARTCAM-992SWIR": {
        "fps": 67.0,
        "fps_text": "67 fps @8bit / 33.5 fps @12bit (official 99x table; rowspan TEC/CL/base)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX992-AABJ-C; USB3 Vision",
    },
    "ARTCAM-992SWIR-TEC": {
        "fps": 67.0,
        "fps_text": "67 fps @8bit / 33.5 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX992-AABA-C TEC; USB3/GigE",
    },
    "ARTCAM-992SWIR-TEC-CL": {
        "fps": 67.0,
        "fps_text": "67 fps @8bit / 33.5 fps @12bit (official 99x table; Camera Link)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "same rowspan as 992SWIR-TEC",
    },
    # IMX993: 94 / 47
    "ARTCAM-993SWIR": {
        "fps": 94.0,
        "fps_text": "94 fps @8bit / 47 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX993-AABJ-C; 2048×1536",
    },
    "ARTCAM-993SWIR-TEC": {
        "fps": 94.0,
        "fps_text": "94 fps @8bit / 47 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX993-AABA-C TEC",
    },
    "ARTCAM-993SWIR-TEC-CL": {
        "fps": 94.0,
        "fps_text": "94 fps @8bit / 47 fps @12bit (official 99x table; Camera Link)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "same rowspan as 993SWIR-TEC",
    },
    # IMX990: 134 / 72
    "ARTCAM-990SWIR": {
        "fps": 134.0,
        "fps_text": "134 fps @8bit / 72 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX990-AABJ-C; 1280×1024",
    },
    "ARTCAM-990SWIR-TEC": {
        "fps": 134.0,
        "fps_text": "134 fps @8bit / 72 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX990-AABA-C TEC",
    },
    "ARTCAM-990SWIR-TEC-CL": {
        "fps": 134.0,
        "fps_text": "134 fps @8bit / 72 fps @12bit (official 99x table; Camera Link)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "same rowspan as 990SWIR-TEC",
    },
    # IMX991: 258 / 137 (except WOM USB2: 131 / 59)
    "ARTCAM-991SWIR": {
        "fps": 258.0,
        "fps_text": "258 fps @8bit / 137 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX991-AABJ-C; 640×512",
    },
    "ARTCAM-991SWIR-TEC": {
        "fps": 258.0,
        "fps_text": "258 fps @8bit / 137 fps @12bit (official 99x table)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "IMX991-AABA-C TEC",
    },
    "ARTCAM-991SWIR-TEC-CL": {
        "fps": 258.0,
        "fps_text": "258 fps @8bit / 137 fps @12bit (official 99x table; Camera Link)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "same rowspan as 991SWIR-TEC",
    },
    "ARTCAM-991SWIR-WOM": {
        "fps": 131.0,
        "fps_text": "131 fps @8bit / 59 fps @12bit (official 99x table; USB2 WOM)",
        "data_source_fps": "official_artray_99xswir_html",
        "clear_est": True,
        "note": "USB2 board-level; lower than USB3 991 family",
    },
    # ---- Soft X-ray: product page has NO frame-rate column ----
    # Sensor max STD 48 fps (Gpixel GSENSE400BSI); USB3 peers ~46 fps (Ximea)
    "ARTCAM-400SX-USB3": {
        "fps_est": 46.0,
        "fps_est_method": "peer_chip_iface",
        "fps_est_source": (
            "Gpixel GSENSE400BSI STD max 48fps; Ximea GSENSE400BSI USB3 46fps; "
            "Andor Sona GSENSE400 48fps; ARTRAY soft-X-rays page omits frame rate"
        ),
        "fps_est_peers_n": 3,
        "data_flag_fps": "peer_estimate",
        "clear_fps": False,  # leave fps null
        "note": "no official fps on soft-X-rays.html; sensor/peer class estimate",
    },
}


def mk(m: str | None) -> str:
    """Normalize model for lookup: strip notes like '※', collapse spaces."""
    s = (m or "").strip()
    s = re.sub(r"\s*[※*].*$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def empty(v) -> bool:
    if v is None or v == "":
        return True
    try:
        return float(v) <= 0
    except (TypeError, ValueError):
        return True


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    by = {mk(k): v for k, v in UPDATES.items()}
    n_real = 0
    n_est = 0
    unmatched_miss: list[str] = []

    for r in rows:
        key = mk(r.get("model"))
        patch = by.get(key)
        if not patch:
            # also try exact original
            patch = UPDATES.get(r.get("model") or "")
        if not patch:
            if empty(r.get("fps")) and empty(r.get("fps_est")):
                unmatched_miss.append(r.get("model") or "?")
            continue

        # only fill when display fps still empty (idempotent)
        if not empty(r.get("fps")) or not empty(r.get("fps_est")):
            # allow overwrite if we have real official and only est exists
            if not empty(r.get("fps")):
                print(f"skip (has fps): {r.get('model')} fps={r.get('fps')}")
                continue
            if patch.get("fps") is None and not empty(r.get("fps_est")):
                print(f"skip (has est): {r.get('model')} est={r.get('fps_est')}")
                continue

        old_fps, old_est = r.get("fps"), r.get("fps_est")
        if patch.get("clear_est"):
            r.pop("fps_est", None)
            r.pop("fps_est_method", None)
            r.pop("fps_est_source", None)
            r.pop("fps_est_peers_n", None)
            if r.get("data_flag_fps") in {"estimated", "peer_estimate", "sibling_estimate"}:
                r.pop("data_flag_fps", None)

        if patch.get("fps") is not None:
            r["fps"] = float(patch["fps"])
            n_real += 1
        if patch.get("fps_est") is not None:
            r["fps_est"] = float(patch["fps_est"])
            n_est += 1
        for fld in (
            "fps_text",
            "data_source_fps",
            "data_flag_fps",
            "fps_est_method",
            "fps_est_source",
            "fps_est_peers_n",
        ):
            if fld in patch and patch[fld] is not None:
                r[fld] = patch[fld]

        prev = r.get("remark") or ""
        note = patch.get("note") or ""
        if "fps_fix_artray" not in prev:
            r["remark"] = (
                f"{prev} | fps_fix_artray: {old_fps}/{old_est} -> "
                f"fps={r.get('fps')} est={r.get('fps_est')}; {note}"
            ).strip(" |")
        print(
            f"{r.get('model')}: fps {old_fps}->{r.get('fps')}  "
            f"est {old_est}->{r.get('fps_est')}  src={patch.get('data_source_fps') or patch.get('fps_est_source', '')[:40]}"
        )

    PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    # mirror CSV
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
        if empty(r.get("fps")) and empty(r.get("fps_est"))
    ]
    print(f"\n[done] real_fps_filled≈{n_real} est_filled≈{n_est}")
    print(f"remaining empty display fps: {len(still)}")
    for m in still:
        print(f"  still: {m}")
    if unmatched_miss:
        # models that were empty but not in UPDATES (should be none after fill)
        left = [m for m in unmatched_miss if m in still]
        if left:
            print(f"unmatched empty: {left}")


if __name__ == "__main__":
    main()
