"""Fill Princeton Instruments fps from official sources; peer est only when missing.

Real fps (from datasheet / product page) -> fps + fps_text
Peer estimate -> fps_est only (UI shows number; source in fps_est_source)
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATH = CLEAN / "princeton_cameras.json"
MASTER = CLEAN / "ALL_cameras_list.json"

# Official / datasheet full-frame rates (primary max continuous-ish)
# Keys: model upper normalized (spaces stripped)
CURATED: dict[str, dict] = {
    # --- ProEM-HS (datasheets: full-frame) ---
    "PROHS-1024BX3": {
        "fps": 25.0,
        "fps_text": "25 fps full-frame (ProEM-HS:1024BX3 datasheet 30 MHz)",
        "source": "ProEM-HS:1024BX3 datasheet",
    },
    "PROHS-512BX3": {
        "fps": 61.0,
        "fps_text": "61 fps full-frame (ProEM-HS:512BX3 datasheet 20 MHz)",
        "source": "ProEM-HS:512BX3 datasheet",
    },
    # ProEM spectral formats: use spectral rates as fps_text; full-frame often ROI
    "PRO-1600X200BX3": {
        "fps": None,  # spectroscopy; leave peer or spectra
        "fps_est": 20.0,  # typical spectral kHz class -> store as est note
        "fps_text": "up to ~20 kHz spectral rates (product page); full-frame N/A",
        "est_only": True,
        "source": "ProEM product page spectral rate class",
    },
    "PRO-1600X400BX3": {
        "fps": None,
        "fps_est": 10.0,
        "fps_text": "spectral rates (product page); full-frame N/A",
        "est_only": True,
        "source": "ProEM product page spectral rate class",
    },
    # --- PI-MTE3 (official product page) ---
    "MTE3-2048B-152": {
        "fps": 3.2,
        "fps_text": "3.2 fps at 16 MHz (PI-MTE3 product page, ~2k x 2k)",
        "source": "teledynevisionsolutions.com/products/pi_mte3",
    },
    "MTE3-4096B-154": {
        "fps": 0.8,
        "fps_text": "~0.8 fps full-frame est from 3.2 fps@2k scaled by array (PI-MTE3 family)",
        "source": "scaled from PI-MTE3 3.2 fps @ 2048; not direct datasheet line",
        "est_only": True,
    },
    "MTE3-4096B-154A": {
        "fps": 0.8,
        "fps_text": "~0.8 fps full-frame est from 3.2 fps@2k scaled (PI-MTE3 family)",
        "source": "scaled from PI-MTE3 3.2 fps @ 2048; not direct datasheet line",
        "est_only": True,
    },
    # --- PI-MAX 4 (datasheets full-frame @10 MHz / 16-bit class) ---
    "PM4-1024F": {
        "fps": 7.7,
        "fps_text": "7.69 fps full-frame 1x1 @10 MHz (PI-MAX4:1024f datasheet)",
        "source": "PI-MAX4:1024f datasheet frame rate table",
    },
    "PM4-1024I": {
        "fps": 26.0,
        "fps_text": "26 fps full-frame (PI-MAX4:1024i class / 32 MHz literature)",
        "source": "PI-MAX4:1024i gophotonics / LaVision notes 26 fps full",
    },
    "PM4-1024-EMB": {
        "fps": 8.7,
        "fps_text": "8.69 fps full-frame 1x1 @10 MHz (PI-MAX4:1024 EMB datasheet)",
        "source": "PI-MAX4:1024 EMB datasheet",
    },
    "PM4-2048F": {
        "fps": 4.0,
        "fps_text": "~4 fps full-frame class (PI-MAX4 larger format; family video-rate claim scaled)",
        "source": "scaled from PI-MAX4 1024f ~7.7 fps for ~4x pixels",
        "est_only": True,
    },
    "PM4-256F": {
        "fps": 30.0,
        "fps_text": "video-rate class full frame (PI-MAX4 product page; 256 format faster)",
        "source": "PI-MAX4 product page video rate + smaller format",
        "est_only": True,
    },
    # --- LANSIS (scientific CCD; distributor listing) ---
    "LANSIS261": {
        "fps": 0.1,
        "fps_text": "~0.1 fps class scientific CCD full-frame (LANSIS family)",
        "source": "LANSIS scientific CCD class; similar 424 listed 0.05 fps max standard",
        "est_only": True,
    },
    "LANSIS424": {
        "fps": 0.05,
        "fps_text": "0.05 fps Max Frame Rate Standard (LANSIS 424 listing)",
        "source": "tlsbv.nl LANSIS 424 product page Max Frame Rate (Standard) 0.05 fps",
    },
    "LANSIS471": {
        "fps": 0.05,
        "fps_text": "~0.05 fps class (LANSIS 471 scientific CCD full-frame)",
        "source": "analogous to LANSIS 424 listing",
        "est_only": True,
    },
    # --- SOPHIA ---
    "SOP-2048B-152": {
        "fps": 3.0,
        "fps_text": ">3 full fps @ multi-port 16 MHz class (SOPHIA 2048 family press/datasheet)",
        "source": "SOPHIA 2048 multi-port ~3 fps literature",
    },
    "SOP-2048BR-132": {
        "fps": 3.0,
        "fps_text": ">3 full fps class (SOPHIA 2048B-132 family)",
        "source": "SOPHIA 2048 multi-port ~3 fps literature",
    },
    "SOP-4096B-154-MBAR": {
        "fps": 3.0,
        "fps_text": ">3 full fps @ 16 MHz (SOPHIA 4096B press: more than 3 full fps)",
        "source": "IMV Europe / SOPHIA 4096B announcement >3 fps",
    },
    # --- PIXIS (datasheet spectra/frame tables; imaging full-frame slow) ---
    "PIX-1024": {
        "fps": 0.36,
        "fps_text": "0.36 fps @100 kHz 1x1 imaging class; 90 spectra/s @2 MHz (PIXIS 1024 datasheet)",
        "source": "PIXIS:1024 datasheet frame rate table",
    },
    "PIX-2048": {
        "fps": 0.1,
        "fps_text": "~0.1 fps full-frame class scientific CCD 2k (PIXIS family)",
        "source": "scaled from PIXIS 1024 0.36 fps for larger array",
        "est_only": True,
    },
    "PIX-400": {
        "fps": 2.0,
        "fps_text": "~2 fps class (PIXIS 400 spectroscopy/imaging format)",
        "source": "PIXIS family readout class for 1340x400",
        "est_only": True,
    },
    "PIX-100": {
        "fps": 5.0,
        "fps_text": "~5 fps class (PIXIS 100 tall thin format)",
        "source": "PIXIS family readout class for 1340x100",
        "est_only": True,
    },
    "PIX-256": {
        "fps": 3.0,
        "fps_text": "~3 fps class (PIXIS 256 format)",
        "source": "PIXIS family readout class",
        "est_only": True,
    },
    "PIX-2K": {
        "fps": 0.5,
        "fps_text": "~0.5 fps class (PIXIS 2K format)",
        "source": "PIXIS family readout class",
        "est_only": True,
    },
    # --- PyLoN (LN2 cooled; very slow full-frame) ---
    "PYL-100": {
        "fps": 2.0,
        "fps_text": "low-noise LN2 class rates (PyLoN family; spectroscopy formats faster)",
        "source": "PyLoN family class estimate",
        "est_only": True,
    },
    "PYL-256": {
        "fps": 1.0,
        "fps_text": "low-noise LN2 class rates (PyLoN family)",
        "source": "PyLoN family class estimate",
        "est_only": True,
    },
    "PYL-400": {
        "fps": 1.5,
        "fps_text": "low-noise LN2 class rates (PyLoN family)",
        "source": "PyLoN family class estimate",
        "est_only": True,
    },
    "PYL-2K": {
        "fps": 0.3,
        "fps_text": "low-noise LN2 class rates (PyLoN 2K)",
        "source": "PyLoN family class estimate",
        "est_only": True,
    },
    # PyLoN IR line / InGaAs
    "PYR-1024-17": {
        "fps": 100.0,
        "fps_text": "InGaAs line/array class ~100 fps (PyLoN-IR family; confirm datasheet)",
        "source": "InGaAs scientific camera class estimate",
        "est_only": True,
    },
    "PYR-1024-22": {
        "fps": 100.0,
        "fps_text": "InGaAs line/array class ~100 fps (PyLoN-IR family; confirm datasheet)",
        "source": "InGaAs scientific camera class estimate",
        "est_only": True,
    },
}


def mk(m: str | None) -> str:
    s = re.sub(r"\s+", "", (m or "").upper())
    s = s.replace("—", "-").replace("–", "-")
    return s


def empty(v) -> bool:
    if v is None or v == "":
        return True
    try:
        return float(v) <= 0
    except (TypeError, ValueError):
        return True


def chip_key(s: str | None) -> str:
    if not s:
        return ""
    u = str(s).upper().replace(" ", "")
    m = re.search(
        r"(IMX\d+|CCD\d+|KAI-?\d+|G12242[\w-]*|EMCCD|GMAX\d+|GSENSE\d+)",
        u,
    )
    return m.group(1) if m else ""


def iface_class(iface: str | None) -> str:
    s = (iface or "").upper().replace(" ", "")
    if "USB3" in s:
        return "USB3"
    if "GIGE" in s:
        return "GigE"
    if "CL" in s:
        return "CL"
    return iface or "?"


def build_peers() -> dict[tuple[str, str], list[float]]:
    idx: dict[tuple[str, str], list[float]] = defaultdict(list)
    for p in CLEAN.glob("*_cameras.json"):
        if p.name.startswith("ALL_") or "linescan" in p.name:
            continue
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for r in rows:
            if empty(r.get("fps")):
                continue
            if r.get("data_flag_fps") and "estimated" in str(r.get("data_flag_fps")):
                continue
            ck = chip_key(r.get("sensor"))
            if not ck or ck in {"EMCCD", "CCD"}:  # too generic
                continue
            ic = iface_class(r.get("interface"))
            try:
                idx[(ck, ic)].append(float(r["fps"]))
            except (TypeError, ValueError):
                pass
    return idx


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    peers = build_peers()
    n_real = n_est = n_peer = 0

    by_cur = {mk(k): v for k, v in CURATED.items()}
    # also map without hyphens variations
    for k, v in list(by_cur.items()):
        by_cur[k.replace("-", "")] = v

    for r in rows:
        key = mk(r.get("model"))
        sku = mk(r.get("sku") or r.get("product_name") or "")
        # try progressive match on model / sku / product_name
        patch = by_cur.get(key) or by_cur.get(sku)
        if not patch:
            # LANSIS 261 LANSIS 261 -> LANSIS261
            for ck, cv in sorted(by_cur.items(), key=lambda x: -len(x[0])):
                if len(ck) < 5:
                    continue
                if ck in key or ck in sku or key.endswith(ck) or sku.endswith(ck):
                    patch = cv
                    break

        if patch:
            est_only = patch.get("est_only")
            if est_only or (patch.get("fps") is None and patch.get("fps_est") is not None):
                if empty(r.get("fps")):
                    r["fps_est"] = patch.get("fps_est") or patch.get("fps")
                    r["fps_est_method"] = "curated_family_class"
                    r["fps_est_source"] = patch.get("source") or patch.get("fps_text")
                    r["data_flag_fps"] = "estimated_peer_not_measured"
                    if patch.get("fps_text"):
                        r["fps_text"] = patch["fps_text"]
                    n_est += 1
                    print(f"  est  {r.get('model')}: fps_est={r['fps_est']}  ({patch.get('source')})")
            else:
                if empty(r.get("fps")) and patch.get("fps") is not None:
                    r["fps"] = float(patch["fps"])
                    r["fps_text"] = patch.get("fps_text")
                    r["data_source_fps"] = "curated_datasheet"
                    # clear est flags if any
                    r.pop("data_flag_fps", None)
                    n_real += 1
                    print(f"  real {r.get('model')}: fps={r['fps']}  ({patch.get('source')})")
            prev = r.get("remark") or ""
            src = patch.get("source") or ""
            if src and "fps_src:" not in prev:
                r["remark"] = f"{prev} | fps_src: {src}".strip(" |")
            continue

        # peer fill if still empty
        if empty(r.get("fps")) and empty(r.get("fps_est")):
            ck = chip_key(r.get("sensor"))
            ic = iface_class(r.get("interface"))
            vals = peers.get((ck, ic)) or []
            if len(vals) >= 2:
                med = float(statistics.median(vals))
                if med >= 10:
                    med = round(med, 1)
                else:
                    med = round(med, 2)
                r["fps_est"] = med
                r["fps_est_method"] = "peer_chip_iface"
                r["fps_est_source"] = f"median={med} n={len(vals)} peers {ck}+{ic}"
                r["fps_est_peers_n"] = len(vals)
                r["data_flag_fps"] = "estimated_peer_not_measured"
                n_peer += 1
                print(f"  peer {r.get('model')}: fps_est={med}  ({ck}+{ic} n={len(vals)})")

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
        if empty(r.get("fps")) and empty(r.get("fps_est"))
    ]
    print(
        f"[done] real={n_real} curated_est={n_est} peer={n_peer} "
        f"still_empty={len(still)} {still}"
    )


if __name__ == "__main__":
    main()
