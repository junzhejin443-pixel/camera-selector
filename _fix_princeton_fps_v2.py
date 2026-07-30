"""Correct Princeton fps after verifying Google/GPT claims vs official sources.

Policy:
  - fps = full-frame 1x1 continuous rate (selection UI)
  - fps_text = provenance + spectral/FVB rates when known
  - Prefer official listed numbers; else ADC formula with method tag
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "princeton_cameras.json"

# model key (normalized) -> patch
# kind: real_official | real_calc_adc | corrected_est
UPDATES: dict[str, dict] = {
    # LANSIS — Teledyne official for 471; ADC calc for 261/424
    "LANSIS471": {
        "fps": 2.49,
        "fps_text": "2.49 fps @1x1 bin (official); 5.02 fps @2x2; FVB class ~50 fps",
        "data_source_fps": "official_teledyne_lansis_471",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: teledynevisionsolutions LANSIS 471 Frame Rate Standard 1x1=2.49",
    },
    "LANSIS261": {
        "fps": 3.6,
        "fps_text": "~3.6 fps full-frame @2 MHz 16-bit (2e6/(2048*263)); FVB ~750 fps class",
        "data_source_fps": "calc_adc_2MHz_2048x263",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: ADC formula 2 MHz / (2048*263); was wrongly 0.1 est",
    },
    "LANSIS424": {
        "fps": 0.47,
        "fps_text": "~0.47 fps full-frame @2 MHz (2e6/(2048*2048)); FVB ~25 fps class",
        "data_source_fps": "calc_adc_2MHz_2048x2048",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: ADC formula; prior 0.05 was distributor 'standard' listing (likely wrong mode)",
    },
    # MTE3 4096
    "MTE3-4096B-154": {
        "fps": 0.85,
        "fps_text": "~0.85 fps full-frame (16 MHz 4-port / 16.7 MP); ROI/kinetics higher",
        "data_source_fps": "calc_adc_16MHz_4port_4096",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: 16 MHz / 16.7e6; was 0.8 est",
    },
    "MTE3-4096B-154A": {
        "fps": 0.85,
        "fps_text": "~0.85 fps full-frame (16 MHz 4-port / 16.7 MP)",
        "data_source_fps": "calc_adc_16MHz_4port_4096",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "same as MTE3-4096B-154",
    },
    # PIXIS — datasheet FVB + full-frame from ADC / official lines
    "PIX-100": {
        "fps": 14.9,
        "fps_text": "~14.9 fps full @2 MHz (2e6/(1340*100)); FVB 750 fps @2 MHz (PIXIS:100 datasheet)",
        "data_source_fps": "calc_adc_2MHz_plus_datasheet_FVB750",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: PIXIS 100 datasheet FVB 750; full-frame ADC calc; was 5 est",
    },
    "PIX-256": {
        "fps": 7.2,
        "fps_text": "~7.2 fps full @2 MHz (2e6/(1024*256)); FVB ~315 fps class",
        "data_source_fps": "calc_adc_2MHz_1024x256",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 3 est; full-frame ADC",
    },
    "PIX-400": {
        "fps": 3.6,
        "fps_text": "3.6 fps full-frame 1x1; FVB 315 fps @2 MHz (PIXIS 100/400 datasheet family)",
        "data_source_fps": "official_pixis_400_fullframe_3.6",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: datasheet family full-frame 3.6 / FVB 315; was 2 est",
    },
    "PIX-2K": {
        "fps": 0.47,
        "fps_text": "~0.47 fps full @2 MHz (2e6/4.19e6); FVB ~25 fps class",
        "data_source_fps": "calc_adc_2MHz_2048x2048",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 0.5 est",
    },
    "PIX-2048": {
        "fps": 0.47,
        "fps_text": "~0.47 fps full @2 MHz (2e6/4.19e6); FVB ~25 fps class",
        "data_source_fps": "calc_adc_2MHz_2048x2048",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 0.1 est",
    },
    # PIX-1024 keep official 0.36 @100kHz from prior datasheet; note FVB faster
    "PIX-1024": {
        "fps": 0.36,
        "fps_text": "0.36 fps @100 kHz 1x1; ~3.1 fps class @2 MHz; 90 spectra/s @2 MHz (PIXIS:1024 datasheet)",
        "data_source_fps": "official_pixis_1024_datasheet",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "keep datasheet 100 kHz line; Google GPT range 0.5-2 was 2 MHz class",
    },
    # PI-MAX4
    "PM4-2048F": {
        "fps": 1.5,
        "fps_text": "1.5 fps full-frame Standard (official product page); spectroscopy burst >10 kHz",
        "data_source_fps": "official_teledyne_pimax4_2048f",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: teledyne product page Frame Rate Standard 1.5 fps; was 4 est wrong",
    },
    "PM4-256F": {
        "fps": 7.0,
        "fps_text": "7 fps full-frame Standard class (PI-MAX4 1024x256 family); kinetics >300 fps",
        "data_source_fps": "official_pimax4_family_standard_7fps",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: PI-MAX4 Standard ~7 fps for 1k formats; was 30 est (kinetics, not full-frame)",
    },
    # ProEM spectral formats
    "PRO-1600X200BX3": {
        "fps": 24.0,
        "fps_text": "~24 fps full @8 MHz EM (8e6/(1600*200)); FVB/spectral >4000 spectra/s",
        "data_source_fps": "calc_adc_8MHz_1600x200",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 20 est; full-frame ADC preferred for UI",
    },
    "PRO-1600X400BX3": {
        "fps": 12.0,
        "fps_text": "~12 fps full @8 MHz EM (8e6/(1600*400)); FVB >2000 spectra/s",
        "data_source_fps": "calc_adc_8MHz_1600x400",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 10 est",
    },
    # PyLoN — official datasheet for 400
    "PYL-400": {
        "fps": 6.0,
        "fps_text": "6 fps full-frame @4 MHz (PyLoN:400 datasheet); FVB 270 fps @4 MHz; kinetics 1700 fps",
        "data_source_fps": "official_pylon_400_datasheet",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "VERIFY: PyLoN:400 datasheet Full Frame 6 fps @4 MHz; was 1.5 est",
    },
    "PYL-100": {
        "fps": 28.0,
        "fps_text": "~28 fps full @4 MHz (4e6/(1340*100)); FVB/kinetics >1000 Hz class",
        "data_source_fps": "calc_adc_4MHz_1340x100",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 2 est (too low)",
    },
    "PYL-256": {
        "fps": 14.0,
        "fps_text": "~14 fps full @4 MHz (4e6/(1024*256)); kinetics >1000 fps class",
        "data_source_fps": "calc_adc_4MHz_1024x256",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 1 est",
    },
    "PYL-2K": {
        "fps": 0.9,
        "fps_text": "~0.9 fps full @4 MHz (4e6/(2048*2048))",
        "data_source_fps": "calc_adc_4MHz_2048x2048",
        "data_flag_fps": None,
        "clear_est": True,
        "note": "was 0.3 est; Google ~0.9",
    },
    # PyLoN IR — leave spectral class as est (no solid full-frame number found)
    "PYR-1024-17": {
        "fps": None,
        "fps_est": 100.0,
        "fps_text": "InGaAs spectral/line rates (spectra/s class); full-frame TBD datasheet",
        "data_flag_fps": "estimated_peer_not_measured",
        "fps_est_method": "class_ingaas_spectral",
        "fps_est_source": "GPT/class estimate spectra/s — not verified full-frame; keep est only",
        "clear_fps": True,
        "note": "GPT 'spectra/s' only; no official full-frame fps found — keep fps empty, est=100",
    },
    "PYR-1024-22": {
        "fps": None,
        "fps_est": 100.0,
        "fps_text": "InGaAs spectral/line rates (spectra/s class); full-frame TBD datasheet",
        "data_flag_fps": "estimated_peer_not_measured",
        "fps_est_method": "class_ingaas_spectral",
        "fps_est_source": "GPT/class estimate spectra/s — not verified full-frame; keep est only",
        "clear_fps": True,
        "note": "same as PYR-1024-17",
    },
}


def mk(m: str | None) -> str:
    return re.sub(r"[\s_\-]+", "", (m or "").upper())


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    by = {mk(k): v for k, v in UPDATES.items()}
    n = 0
    for r in rows:
        key = mk(r.get("model"))
        patch = None
        for ck, cv in sorted(by.items(), key=lambda x: -len(x[0])):
            if ck in key or key.endswith(ck):
                patch = cv
                break
        if not patch:
            continue
        old_fps, old_est = r.get("fps"), r.get("fps_est")
        if patch.get("clear_fps"):
            r["fps"] = None
        if patch.get("fps") is not None:
            r["fps"] = float(patch["fps"])
        if patch.get("clear_est"):
            r.pop("fps_est", None)
            r.pop("fps_est_method", None)
            r.pop("fps_est_source", None)
            r.pop("fps_est_peers_n", None)
            r.pop("data_flag_fps", None)
        if patch.get("fps_est") is not None:
            r["fps_est"] = float(patch["fps_est"])
        for fld in (
            "fps_text",
            "data_source_fps",
            "data_flag_fps",
            "fps_est_method",
            "fps_est_source",
        ):
            if fld in patch and patch[fld] is not None:
                r[fld] = patch[fld]
            elif fld in patch and patch[fld] is None and fld == "data_flag_fps":
                r.pop("data_flag_fps", None)
        prev = r.get("remark") or ""
        note = patch.get("note") or ""
        if "fps_verify_v2" not in prev:
            r["remark"] = (
                f"{prev} | fps_verify_v2: {old_fps}/{old_est} -> "
                f"fps={r.get('fps')} est={r.get('fps_est')}; {note}"
            ).strip(" |")
        n += 1
        print(
            f"{r.get('model')}: fps {old_fps}->{r.get('fps')}  "
            f"est {old_est}->{r.get('fps_est')}"
        )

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
    print(f"[done] updated={n}")


if __name__ == "__main__":
    main()
