"""
Matrix Vision / Balluff industrial area-scan cameras.

Sources (live Balluff marketing site often 403):
  - assets.balluff.com technical docs (sensor overview tables)
  - web.archive.org historical MATRIX VISION comparison tables

Usage:
  python -m scrapers.brands.matrixvision.adapter
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

RAW_DIR = _ROOT / "storage" / "raw" / "matrixvision"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Balluff technical documentation (sensor overviews)
DOC_PAGES = [
    # USB3 BVS CA-SF / mvBlueFOX3
    "https://assets.balluff.com/documents/DRF_957345_AA_000/mvBC_page_introduction.html",
    "https://assets.balluff.com/documents/DRF_957345_AA_000/mvBC_page_sensors.html",
    "https://assets.balluff.com/documents/DRF_957345_AA_000/mvBC_page_tech.html",
    # GigE BVS CA-GX / mvBlueCOUGAR-X
    "https://assets.balluff.com/documents/DRF_957327_AA_000/mvBC_page_introduction.html",
    "https://assets.balluff.com/documents/DRF_957327_AA_000/mvBC_page_sensors.html",
    "https://assets.balluff.com/documents/DRF_957327_AA_000/mvBC_page_tech.html",
    # 5GigE BVS CA-GV
    "https://assets.balluff.com/documents/DRF_959442_AA_000/mvBC_page_introduction.html",
    "https://assets.balluff.com/documents/DRF_959442_AA_000/mvBC_page_sensors.html",
    "https://assets.balluff.com/documents/DRF_959442_AA_000/mvBC_page_tech.html",
]

# Wayback product comparison tables
ARCHIVE_PAGES = [
    "https://web.archive.org/web/20211026214642/https://www.matrix-vision.com/GigE-Vision-camera-mvbluecougar-x.html",
    "https://web.archive.org/web/20220121174040/https://www.matrix-vision.com/USB3-vision-camera-mvbluefox3.html",
    "https://web.archive.org/web/20211026204340/https://www.matrix-vision.com/Dual-GigE-Vision-camera-mvbluecougar-xd.html",
]

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    }
)


def http_get(url: str, tries: int = 3, timeout: int = 55) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    print(f"  [warn] fail {url}: {last}", flush=True)
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper().replace(" ", "")
    if "BLUECOUGAR-XD" in m or "BLUECOUGARXD" in m or "CA-GX2" in m:
        return "mvBlueCOUGAR-XD"
    if "BLUECOUGAR-XT" in m or "BLUECOUGARXT" in m:
        return "mvBlueCOUGAR-XT"
    if "BLUECOUGAR-X" in m or "BLUECOUGARX" in m or "CA-GX" in m:
        return "mvBlueCOUGAR-X"
    if "BLUECOUGAR" in m:
        return "mvBlueCOUGAR"
    if "BLUEFOX3-M" in m or "BLUEFOX3M" in m:
        return "mvBlueFOX3-M"
    if "BLUEFOX3" in m or "CA-SF" in m:
        return "mvBlueFOX3"
    if "BLUEFOX-MLC" in m or "CA-MLC" in m:
        return "mvBlueFOX-MLC"
    if "BLUEFOX-IGC" in m or "CA-IGC" in m:
        return "mvBlueFOX-IGC"
    if "BLUEFOX" in m:
        return "mvBlueFOX"
    if "CA-GV" in m:
        return "BVS CA-GV"
    if m.startswith("BVS"):
        return "BVS CA"
    return "Matrix Vision"


def iface_from_series(series: str, page_hint: str = "") -> str | None:
    s = f"{series} {page_hint}".upper()
    if "USB3" in s or "BLUEFOX3" in s or "CA-SF" in s:
        return "USB3"
    if "5GIGE" in s or "CA-GV" in s or "GIGE" in s and "5" in s:
        return "5GigE"
    if "10GIGE" in s or "BLUECOUGAR-XT" in s or "XT" in s and "COUGAR" in s:
        return "10GigE"
    if "DUAL" in s or "BLUECOUGAR-XD" in s or "CA-GX2" in s:
        return "Dual GigE"
    if "GIGE" in s or "BLUECOUGAR" in s or "CA-GX" in s:
        return "GigE"
    if "USB2" in s or "BLUEFOX-MLC" in s or "BLUEFOX-IGC" in s or "USB 2" in s:
        return "USB2"
    return None


def extract_balluff_fps(raw: str | None, *, prefer_xd: bool = False) -> float | None:
    """Parse Balluff Max.FPS cell text into a single float.

    Prefers continuous **streaming** rate over burst when both listed.
    For 'A / B (-XD)' pairs: prefer_xd selects B else A.
    """
    if not raw:
        return None
    s = str(raw).replace(",", " ").replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if not s or s in {"-", "x", "—"}:
        return None

    # Prefer streaming segment when present
    part = s
    m_stream = re.search(
        r"(?:\|\s*)?([^|]*?\bstreaming\b[^|]*)",
        s,
        re.I,
    )
    if m_stream:
        part = m_stream.group(1)
    else:
        # "burst ... / N [streaming]" or "burst / streaming" pair
        m = re.search(
            r"([\d.]+)\s*(?:\[[^\]]*\])?\s*/\s*([\d.]+)\s*(?:\[[^\]]*streaming[^\]]*\])?",
            s,
            re.I,
        )
        if m and re.search(r"streaming", s, re.I):
            try:
                return float(m.group(2))
            except ValueError:
                pass

    # A / B (-XD)
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*\(\s*-?\s*XD\s*\)",
        part,
        re.I,
    )
    if m:
        try:
            return float(m.group(2) if prefer_xd else m.group(1))
        except ValueError:
            pass

    nums = re.findall(r"\d+(?:\.\d+)?", part)
    if not nums:
        nums = re.findall(r"\d+(?:\.\d+)?", s)
    if not nums:
        return None
    try:
        # if prefer_xd and multiple numbers without clear pair, take last
        if prefer_xd and len(nums) >= 2:
            return float(nums[-1])
        return float(nums[0])
    except ValueError:
        return None


def parse_balluff_sensor_fps_map(html: str) -> dict[str, dict[str, Any]]:
    """From sensors overview tables: sensor_upper → {fps, fps_xd, raw, suffix}.

    One entry per sensor name (last wins if duplicated across tables).
    """
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, dict[str, Any]] = {}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 3:
            continue
        params: dict[str, list[str]] = {}
        for tr in rows:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not cells:
                continue
            key = cells[0].strip().rstrip(":")
            params[key] = cells[1:]

        name_key = next(
            (k for k in params if re.search(r"sensor\s*name", k, re.I)), None
        )
        fps_key = next(
            (
                k
                for k in params
                if re.search(r"max\.?\s*fps|max\.?\s*frame\s*rate|frame\s*rate\s*\[", k, re.I)
            ),
            None,
        )
        if not name_key or not fps_key:
            continue
        names = params[name_key]
        fpss = params[fps_key]
        for i, name in enumerate(names):
            name = (name or "").strip()
            if not name or name in {"-", "x"}:
                continue
            fr = fpss[i] if i < len(fpss) else ""
            if not fr or fr in {"-", "x"}:
                continue
            key = re.sub(r"\s+", "", name.upper())
            # strip common suffixes
            key = re.sub(r"\(.*?\)", "", key).strip()
            out[key] = {
                "sensor": name,
                "raw": fr,
                "fps": extract_balluff_fps(fr, prefer_xd=False),
                "fps_xd": extract_balluff_fps(fr, prefer_xd=True),
            }
    return out


def fill_fps_from_sensor_maps(
    rows: list[dict[str, Any]],
    family_maps: dict[str, dict[str, dict[str, Any]]],
) -> int:
    """Fill missing fps using (page_family / series) → sensor → fps maps."""
    filled = 0
    for r in rows:
        if r.get("fps") not in (None, "", 0):
            continue
        sensor = (r.get("sensor") or "").strip()
        if not sensor:
            continue
        sk = re.sub(r"\s+", "", sensor.upper())
        sk = re.sub(r"\(.*?\)", "", sk).strip()

        fam = (r.get("page_family") or "").upper()
        series = (r.get("series") or "").upper()
        model = (r.get("model") or r.get("mv_model") or "").upper()
        is_xd = "XD" in series or "XD" in model or "CA-GX2" in model

        # family candidates in priority order
        cands: list[str] = []
        if fam:
            cands.append(fam)
        if "SF" in fam or "BLUEFOX3" in series or "CA-SF" in model:
            cands.append("CA-SF")
        if "GX" in fam or "BLUECOUGAR" in series or "CA-GX" in model:
            cands.append("CA-GX")
        if "GV" in fam or "CA-GV" in model:
            # 5GigE docs often incomplete → fall back to GigE map (conservative)
            cands.extend(["CA-GV", "CA-GX"])
        cands.append("CA-SF")
        cands.append("CA-GX")

        seen: set[str] = set()
        info = None
        used_fam = None
        for f in cands:
            if f in seen:
                continue
            seen.add(f)
            m = family_maps.get(f) or {}
            if sk in m:
                info = m[sk]
                used_fam = f
                break
            # loose: IMX250 vs IMX250LQR
            for mk, mv in m.items():
                if len(mk) < 4:
                    continue
                if sk.startswith(mk) or mk.startswith(sk):
                    info = mv
                    used_fam = f
                    break
            if info is not None:
                break
        if not info:
            continue
        fps = info.get("fps_xd") if is_xd else info.get("fps")
        if fps is None:
            fps = info.get("fps")
        if fps is None:
            continue
        r["fps"] = float(fps)
        note = f"fps_from_sensor_doc:{used_fam}:{str(info.get('raw', ''))[:60]}"
        prev = r.get("remark") or ""
        if "fps_from_sensor_doc" not in prev:
            r["remark"] = f"{prev} | {note}".strip(" |")
        filled += 1
    return filled


def load_sensor_fps_maps_from_raw() -> dict[str, dict[str, dict[str, Any]]]:
    """Load CA-SF / CA-GX / CA-GV sensor FPS maps from cached Balluff HTML."""
    mapping = {
        "CA-SF": [
            "doc_documents_DRF_957345_AA_000_mvBC_page_sensors_html.html",
            "doc_om_documents_DRF_957345_AA_000_mvBC_page_sensors_html.html",
        ],
        "CA-GX": [
            "doc_documents_DRF_957327_AA_000_mvBC_page_sensors_html.html",
            "doc_om_documents_DRF_957327_AA_000_mvBC_page_sensors_html.html",
        ],
        "CA-GV": [
            "doc_documents_DRF_959442_AA_000_mvBC_page_sensors_html.html",
        ],
    }
    family_maps: dict[str, dict[str, dict[str, Any]]] = {}
    for fam, names in mapping.items():
        for name in names:
            p = RAW_DIR / name
            if not p.exists():
                continue
            m = parse_balluff_sensor_fps_map(
                p.read_text(encoding="utf-8", errors="ignore")
            )
            if m:
                family_maps[fam] = m
                print(f"[fps-map] {fam} sensors={len(m)} from {name}", flush=True)
                break
    return family_maps


def parse_sensor_blob(blob: str) -> tuple[str | None, str | None, float | None, str | None, str | None]:
    """
    Parse strings like:
      1.2 Mpix, 1280 x 960, 1/3'', MT9M031, CMOS
    Return sensor, res_text, mp, optical, tech
    """
    s = blob.replace("\xa0", " ").replace("″", '"').replace("''", '"')
    mp = None
    m = re.search(r"([\d.]+)\s*Mpix", s, re.I)
    if m:
        mp = float(m.group(1))
    res_w = res_h = res_text = None
    m = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", s)
    if m:
        res_w, res_h = int(m.group(1)), int(m.group(2))
        res_text = f"{res_w}x{res_h}"
        if mp is None:
            mp = round(res_w * res_h / 1e6, 2)
    optical = None
    m = re.search(r"(1/\d+(?:\.\d+)?|1\.1|2/3|1)\s*[\"']?", s)
    if m:
        optical = m.group(1) if '"' in s[m.start() : m.end() + 2] or "''" in blob else m.group(1)
        if not str(optical).endswith('"') and re.match(r"[\d./]+", str(optical)):
            optical = f'{optical}"'
    # sensor PN - last CMOS/CCD chip token
    sensor = None
    m = re.search(
        r"\b(IMX\d+[A-Z0-9-]*|MT9[\w-]+|AR\d+[\w-]*|EV76C\d+[\w-]*|PYTHON[\w-]*|"
        r"CMV[\w-]+|GMAX[\w-]+|GSENSE[\w-]*|ICX[\w-]+)\b",
        s,
        re.I,
    )
    if m:
        sensor = m.group(1)
    tech = None
    if re.search(r"\bCMOS\b", s, re.I):
        tech = "CMOS"
    if re.search(r"\bCCD\b", s, re.I):
        tech = "CCD"
    return sensor, res_text, mp, optical, tech


def parse_balluff_sensor_tables(html: str, page_url: str, family: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        # need sensor + model columns
        if not any("sensor" in h for h in hdr) and not any("model" in h for h in hdr):
            # sometimes no header - first row is data with "Mpix"
            first = " ".join(hdr)
            if "mpix" not in first.lower() and "bvs" not in first.lower():
                continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(hdr):
                    if n in h:
                        return i
            return None

        i_sensor = col("sensor")
        i_model = col("model name")
        i_mv = col("matrix vision", "matrix")
        # if header is wrong, try content-based
        for tr in rows[1:] if any("sensor" in h or "model" in h for h in hdr) else rows:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) < 2:
                continue
            blob = cells[i_sensor] if i_sensor is not None and i_sensor < len(cells) else cells[0]
            if "Mpix" not in blob and "x" not in blob.lower():
                # maybe swapped
                for c in cells:
                    if "Mpix" in c or re.search(r"\d{3,5}\s*[x×]\s*\d{3,5}", c):
                        blob = c
                        break
            balluff = None
            mv = None
            if i_model is not None and i_model < len(cells):
                balluff = cells[i_model]
            if i_mv is not None and i_mv < len(cells):
                mv = cells[i_mv]
            # fallback positions
            for c in cells:
                if re.search(r"BVS\s*CA-", c, re.I):
                    balluff = balluff or c
                if re.search(r"mvBlue", c, re.I):
                    mv = mv or c
            if not balluff and not mv:
                continue
            if not re.search(r"BVS|mvBlue|Mpix|\d{3,5}\s*[x×]", " ".join(cells), re.I):
                continue

            sensor, res_text, mp, optical, tech = parse_sensor_blob(blob)
            res_w = res_h = None
            if res_text:
                res_w, res_h, res_text = parse_resolution_hv(res_text.replace("×", "x"))

            # expand G/C mono/color pairs into two models when listed as G/C
            color_variants: list[tuple[str, str, str]] = []
            for label in (balluff, mv):
                if not label:
                    continue
            # prefer MATRIX VISION name as primary model, else Balluff
            base_mv = (mv or "").strip()
            base_bf = (balluff or "").strip()
            # handle G/C suffix meaning mono/color options
            pairs = []
            for base, brand_code in ((base_mv, "mv"), (base_bf, "bvs")):
                if not base:
                    continue
                if re.search(r"G/C|G\/C", base):
                    mono = re.sub(r"G/C", "G", base)
                    color = re.sub(r"G/C", "C", base)
                    pairs.append((mono, "Mono", "黑白"))
                    pairs.append((color, "Color", "彩色"))
                else:
                    # trailing G or C
                    if base.upper().endswith("C") and not base.upper().endswith("ZC"):
                        # could be color or model letter
                        if re.search(r"[0-9]C$|[GC]C$", base.upper()) or base.upper().endswith("ZC"):
                            col, cz = ("Color", "彩色") if base.upper().endswith("C") and not base.upper().endswith("G") else ("Mono", "黑白")
                        else:
                            col, cz = "Mono", "黑白"
                    elif base.upper().endswith("G"):
                        col, cz = "Mono", "黑白"
                    else:
                        col, cz = None, None
                    pairs.append((base, col or "Mono", cz or "黑白"))

            # dedupe pairs by model string
            seen_m = set()
            for model, color, color_zh in pairs:
                model = re.sub(r"\s+", " ", model).strip()
                if not model or model in seen_m:
                    continue
                seen_m.add(model)
                # if only balluff listed once without G/C, single row
                series = series_from_model(model)
                iface = iface_from_series(series, page_url + " " + family)
                vendor = guess_sensor_vendor(sensor) if sensor else None

                out.append(
                    {
                        "model": model,
                        "brand": "Matrix Vision",
                        "brand_en": "Matrix Vision / Balluff",
                        "balluff_model": base_bf or None,
                        "mv_model": base_mv or None,
                        "series": series,
                        "category": "Area Scan",
                        "product_name": model,
                        "sensor": sensor,
                        "sensor_raw": blob[:100],
                        "chip_vendor_guess": vendor,
                        "res_w": res_w,
                        "res_h": res_h,
                        "res_text": res_text,
                        "pixel_um": None,
                        "optical_format": optical,
                        "shutter": None,
                        "color": color,
                        "color_zh": color_zh,
                        "mp": mp,
                        "fps": None,
                        "interface": iface,
                        "lens_mount": "C-mount",
                        "url": page_url,
                        "docs_url": page_url,
                        "source": f"assets.balluff.com techdoc ({family})",
                        "status": "online_docs",
                        "scraped_at": date.today().isoformat(),
                        "remark": tech,
                        "page_family": family,
                    }
                )
    return out


def parse_archive_cougar_tables(html: str, page_url: str, series: str, interface: str) -> list[dict[str, Any]]:
    """Parse mvBlueCOUGAR comparison tables: Model row + Resolution + MPixel + FPS + Shutter."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 4:
            continue
        # find Model row
        model_codes: list[str] = []
        model_row_i = None
        for i, tr in enumerate(rows):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if cells and cells[0].lower() in {"model", "models"}:
                model_codes = [c for c in cells[1:] if c and c not in {"", "-"}]
                model_row_i = i
                break
        if not model_codes:
            continue
        # collect param rows
        params: dict[str, list[str]] = {}
        for tr in rows[model_row_i + 1 :]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not cells:
                continue
            key = cells[0].strip()
            vals = cells[1 : 1 + len(model_codes)]
            while len(vals) < len(model_codes):
                vals.append("")
            params[key] = vals

        # need resolution
        if not any(re.search(r"resolution|mpixel|frame rate|shutter", k, re.I) for k in params):
            continue

        def pget(key_sub: str, idx: int) -> str | None:
            for k, vals in params.items():
                if key_sub.lower() in k.lower():
                    if idx < len(vals) and vals[idx]:
                        return vals[idx]
            return None

        for i, code in enumerate(model_codes):
            code = code.strip()
            if not re.match(r"^[\d]+[a-z]?$", code, re.I) and not re.match(r"^[a-z0-9]+$", code, re.I):
                # allow 100f, 102f, 1020
                if not re.match(r"^\d{2,5}[a-z0-9]*$", code, re.I):
                    continue
            model = f"{series}-{code}"
            res_raw = pget("Resolution", i)
            res_w = res_h = res_text = None
            if res_raw:
                res_w, res_h, res_text = parse_resolution_hv(res_raw.replace("×", "x"))
            mp = parse_mp(pget("MPixel", i) or pget("MPix", i))
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)
            fps_raw = (
                pget("frame rate", i)
                or pget("Max. frame", i)
                or pget("Max. FPS", i)
            )
            is_xd = "XD" in series.upper()
            fps = extract_balluff_fps(fps_raw, prefer_xd=is_xd) if fps_raw else None
            if fps is None and fps_raw:
                fps = parse_fps(fps_raw)
            shutter = normalize_shutter(pget("Shutter", i))
            optical = pget("Sensor size", i)
            if optical and not str(optical).endswith('"'):
                optical = f'{optical}"'
            variant = pget("Variant", i) or "G / C"
            # expand mono/color
            colors = [("G", "Mono", "黑白"), ("C", "Color", "彩色")] if "G" in (variant or "").upper() and "C" in (variant or "").upper() else [(None, "Mono", "黑白")]
            for suf, color, color_zh in colors:
                mname = f"{model}{suf}" if suf else model
                out.append(
                    {
                        "model": mname,
                        "brand": "Matrix Vision",
                        "brand_en": "Matrix Vision / Balluff",
                        "balluff_model": None,
                        "mv_model": mname,
                        "series": series,
                        "category": "Area Scan",
                        "product_name": mname,
                        "sensor": None,
                        "sensor_raw": None,
                        "chip_vendor_guess": None,
                        "res_w": res_w,
                        "res_h": res_h,
                        "res_text": res_text,
                        "pixel_um": None,
                        "optical_format": optical,
                        "shutter": shutter,
                        "color": color,
                        "color_zh": color_zh,
                        "mp": mp,
                        "fps": fps,
                        "interface": interface,
                        "lens_mount": "C-mount",
                        "url": page_url,
                        "docs_url": page_url,
                        "source": "web.archive.org matrix-vision comparison",
                        "status": "archive",
                        "scraped_at": date.today().isoformat(),
                        "remark": f"variant={variant}" if variant else None,
                        "page_family": series,
                    }
                )
    return out


def parse_balluff_intro_model_tables(html: str, page_url: str, family: str) -> list[dict[str, Any]]:
    """Parse intro pages with Sensor | Model name | MATRIX VISION model name tables."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        hdr = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
        hlow = [h.lower() for h in hdr]
        if not (any("sensor" in h for h in hlow) and any("model" in h for h in hlow)):
            continue
        i_sensor = next((i for i, h in enumerate(hlow) if "sensor" in h), 0)
        i_bvs = next((i for i, h in enumerate(hlow) if "model" in h and "matrix" not in h), None)
        i_mv = next((i for i, h in enumerate(hlow) if "matrix" in h), None)
        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_sensor:
                continue
            blob = cells[i_sensor]
            if "Mpix" not in blob and not re.search(r"\d{3,5}\s*[x×]\s*\d{3,5}", blob):
                continue
            bvs = cells[i_bvs] if i_bvs is not None and i_bvs < len(cells) else ""
            mv = cells[i_mv] if i_mv is not None and i_mv < len(cells) else ""
            sensor, res_text, mp, optical, tech = parse_sensor_blob(blob)
            res_w = res_h = None
            if res_text:
                res_w, res_h, res_text = parse_resolution_hv(res_text.replace("×", "x"))

            # expand G/C
            bases = []
            for label in (mv, bvs):
                if not label:
                    continue
                if re.search(r"G/C", label):
                    bases.append(re.sub(r"G/C", "G", label))
                    bases.append(re.sub(r"G/C", "C", label))
                else:
                    bases.append(label)
            # prefer unique
            for model in dict.fromkeys(bases):
                model = model.strip()
                if not model:
                    continue
                color, color_zh = ("Color", "彩色") if re.search(r"[^A-Z0-9]C$|C$", model.upper()) and not model.upper().endswith("G") and re.search(r"[0-9GC]C$", model.upper()) else ("Mono", "黑白")
                if model.upper().endswith("G") or re.search(r"[0-9]G$", model.upper()):
                    color, color_zh = "Mono", "黑白"
                if model.upper().endswith("C") or re.search(r"[0-9]C$", model.upper()):
                    color, color_zh = "Color", "彩色"
                series = series_from_model(model)
                iface = iface_from_series(series, page_url + family)
                out.append(
                    {
                        "model": model,
                        "brand": "Matrix Vision",
                        "brand_en": "Matrix Vision / Balluff",
                        "balluff_model": bvs or None,
                        "mv_model": mv or None,
                        "series": series,
                        "category": "Area Scan",
                        "product_name": model,
                        "sensor": sensor,
                        "sensor_raw": blob[:120],
                        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                        "res_w": res_w,
                        "res_h": res_h,
                        "res_text": res_text,
                        "pixel_um": None,
                        "optical_format": optical,
                        "shutter": None,
                        "color": color,
                        "color_zh": color_zh,
                        "mp": mp,
                        "fps": None,
                        "interface": iface,
                        "lens_mount": "C-mount",
                        "url": page_url,
                        "docs_url": page_url,
                        "source": f"assets.balluff.com ({family})",
                        "status": "online_docs",
                        "scraped_at": date.today().isoformat(),
                        "remark": tech,
                        "page_family": family,
                    }
                )
    return out


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    for url in DOC_PAGES:
        print(f"[doc] {url}", flush=True)
        r = http_get(url)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", url)[-50:]
        (RAW_DIR / f"doc_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        family = "CA-SF" if "957345" in url else ("CA-GX" if "957327" in url else ("CA-GV" if "959442" in url else "BVS"))
        part = parse_balluff_intro_model_tables(r.text, url, family)
        print(f"  tables models={len(part)}", flush=True)
        rows.extend(part)
        time.sleep(0.25)

    for url in ARCHIVE_PAGES:
        print(f"[archive] {url[:80]}...", flush=True)
        r = http_get(url)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", url)[-50:]
        (RAW_DIR / f"arch_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        if "bluecougar-x" in url.lower() and "xd" not in url.lower():
            part = parse_archive_cougar_tables(r.text, url, "mvBlueCOUGAR-X", "GigE")
        elif "bluecougar-xd" in url.lower() or "Dual-GigE" in url:
            part = parse_archive_cougar_tables(r.text, url, "mvBlueCOUGAR-XD", "Dual GigE")
        elif "bluefox3" in url.lower():
            part = parse_archive_cougar_tables(r.text, url, "mvBlueFOX3", "USB3")
            # also try balluff-style tables if present
            part += parse_balluff_intro_model_tables(r.text, url, "mvBlueFOX3")
        else:
            part = parse_balluff_intro_model_tables(r.text, url, "archive")
        print(f"  rows={len(part)}", flush=True)
        rows.extend(part)
        time.sleep(0.3)

    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        # normalize
        key = re.sub(r"\s+", "", key)
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        score = lambda x: sum(
            1 for k in ("res_w", "fps", "sensor", "mp", "interface", "optical_format") if x.get(k)
        )
        if score(r) > score(prev):
            best[key] = r
    out = list(best.values())
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "matrixvision_cameras.json"
    cpath = CLEAN_DIR / "matrixvision_cameras.csv"
    jpath.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with cpath.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[out] {jpath} ({len(rows)})", flush=True)
    print(f"[out] {cpath}", flush=True)

    (RAW_DIR / "import_meta.json").write_text(
        json.dumps(
            {
                "brand": "Matrix Vision",
                "count": len(rows),
                "source": "balluff assets + archive",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_s = [r for r in rows if r.get("sensor")]
        if with_s:
            write_chips(build_index(with_s), prefix="matrixvision_sensors")
        else:
            print("[chip] no chip PN", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("mv_model", "MV型号"),
        ("balluff_model", "Balluff型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("sensor", "传感器"),
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "分辨率宽"),
        ("res_h", "分辨率高"),
        ("res_text", "分辨率"),
        ("mp", "像素数_MP"),
        ("pixel_um", "像元_um"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("fps", "帧率_fps"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("url", "文档/页面"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "MatrixVision面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for c, (_, lab) in enumerate(cols, 1):
        cell = ws.cell(1, c, lab)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for ri, row in enumerate(rows, 2):
        for c, (k, _) in enumerate(cols, 1):
            cell = ws.cell(ri, c, row.get(k))
            cell.border = thin
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows)+1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 24

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Matrix Vision / Balluff — 工业面阵（文档+历史站）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "来源: assets.balluff.com tech docs + web.archive matrix-vision"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "matrixvision_cameras.xlsx"
    out2 = DESKTOP / "MatrixVision_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "MatrixVision_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


# Manual verified FPS (streaming continuous). Burst kept in remark/fps_burst.
# Source: Balluff / MATRIX VISION public sensor docs + user cross-check.
CURATED_FPS_BY_MODEL: dict[str, dict[str, Any]] = {
    # IMX900 GigE = BVS CA-GX0-0032B* = mvBlueCOUGAR-X104k*
    "BVS CA-GX0-0032BG": {
        "fps": 64.8,
        "fps_burst": 148.2,
        "pixel_um": 2.25,
        "shutter": "Global",
        "sensor": "IMX900",
        "note": "streaming 64.8 / burst 148.2 (IMX900 GigE)",
    },
    "BVS CA-GX0-0032BC": {
        "fps": 64.8,
        "fps_burst": 148.2,
        "pixel_um": 2.25,
        "shutter": "Global",
        "sensor": "IMX900",
        "note": "streaming 64.8 / burst 148.2 (IMX900 GigE)",
    },
    "mvBlueCOUGAR-X104kG": {
        "fps": 64.8,
        "fps_burst": 148.2,
        "pixel_um": 2.25,
        "shutter": "Global",
        "sensor": "IMX900",
        "note": "alias of BVS CA-GX0-0032BG",
    },
    "mvBlueCOUGAR-X104kC": {
        "fps": 64.8,
        "fps_burst": 148.2,
        "pixel_um": 2.25,
        "shutter": "Global",
        "sensor": "IMX900",
        "note": "alias of BVS CA-GX0-0032BC",
    },
    # IMX900 5GigE GV
    "BVS CA-GV1-0032BG": {
        "fps": 94.8,
        "fps_burst": 300,
        "pixel_um": 2.25,
        "shutter": "Global",
        "sensor": "IMX900",
        "note": "streaming 94.8 / burst ~215-300 (IMX900 GV Mono)",
    },
    "BVS CA-GV1-0032BC": {
        "fps": 94.8,
        "fps_burst": 215,
        "pixel_um": 2.25,
        "shutter": "Global",
        "sensor": "IMX900",
        "note": "streaming 94.8 / burst ~215 (IMX900 GV Color)",
    },
    # IMX901 5GigE GV2 — Balluff tech doc Max. FPS 53.3 (35.2)
    # https://assets.balluff.com/documents/DRF_959442_AA_000/mvBlue_models_BVS_CA-GV2-0164AG_.html
    # https://assets.balluff.com/documents/DRF_959442_AA_000/mvBlue_models_BVS_CA-GV2-0164AC_.html
    # 53.3 = free-running max (primary); (35.2) ≈ 12-bit/heavier format continuous
    "BVS CA-GV2-0164AG": {
        "fps": 53.3,
        "fps_burst": 53.3,
        "fps_12bit": 35.2,
        "pixel_um": 2.74,
        "shutter": "Global",
        "sensor": "IMX901",
        "res_w": 8016,
        "res_h": 2048,
        "res_text": "8016x2048",
        "mp": 16.4,
        "optical_format": '1.4"',
        "note": "Balluff official Max.FPS 53.3 (35.2); IMX901 2.74um Global 1.4\" 5GigE",
    },
    "BVS CA-GV2-0164AC": {
        "fps": 53.3,
        "fps_burst": 53.3,
        "fps_12bit": 35.2,
        "pixel_um": 2.74,
        "shutter": "Global",
        "sensor": "IMX901",
        "res_w": 8016,
        "res_h": 2048,
        "res_text": "8016x2048",
        "mp": 16.4,
        "optical_format": '1.4"',
        "note": "Balluff official Max.FPS 53.3 (35.2); IMX901 Color 2.74um Global 1.4\" 5GigE",
    },
}


def apply_curated_fps(rows: list[dict[str, Any]]) -> int:
    """Apply hand-verified model → streaming fps (and pixel/shutter when known)."""
    by = {re.sub(r"\s+", "", k.upper()): v for k, v in CURATED_FPS_BY_MODEL.items()}
    n = 0
    for r in rows:
        m = re.sub(r"\s+", "", (r.get("model") or "").upper())
        patch = by.get(m)
        if not patch:
            continue
        r["fps"] = patch["fps"]
        if patch.get("fps_burst") is not None:
            r["fps_burst"] = patch["fps_burst"]
        if patch.get("fps_12bit") is not None:
            r["fps_12bit"] = patch["fps_12bit"]
        if patch.get("pixel_um") is not None:
            r["pixel_um"] = patch["pixel_um"]
        if patch.get("shutter"):
            r["shutter"] = patch["shutter"]
        if patch.get("sensor"):
            r["sensor"] = patch["sensor"]
            r["chip_vendor_guess"] = guess_sensor_vendor(patch["sensor"]) or r.get(
                "chip_vendor_guess"
            )
        for fld in ("res_w", "res_h", "res_text", "mp", "optical_format"):
            if patch.get(fld) is not None:
                r[fld] = patch[fld]
        r["data_source_fps"] = "curated_balluff_matrix_vision"
        note = patch.get("note") or ""
        prev = r.get("remark") or ""
        if "curated_fps" not in prev:
            r["remark"] = f"{prev} | curated_fps: {note}".strip(" |")
        n += 1
    return n


def fill_fps_on_clean(*, write: bool = True) -> list[dict[str, Any]]:
    """Fill missing fps on existing clean JSON from cached sensor docs (no network)."""
    jpath = CLEAN_DIR / "matrixvision_cameras.json"
    rows = json.loads(jpath.read_text(encoding="utf-8"))
    before = sum(1 for r in rows if r.get("fps") not in (None, "", 0))
    maps = load_sensor_fps_maps_from_raw()
    n = fill_fps_from_sensor_maps(rows, maps)
    n2 = apply_curated_fps(rows)
    after = sum(1 for r in rows if r.get("fps") not in (None, "", 0))
    print(
        f"[fps-fill] auto={n} curated={n2}  with_fps {before} → {after} / {len(rows)}",
        flush=True,
    )
    if write:
        write_outputs(rows)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description="Matrix Vision / Balluff area-scan")
    ap.add_argument(
        "--fill-fps-only",
        action="store_true",
        help="Only fill missing fps from cached Balluff sensor docs (no network)",
    )
    args = ap.parse_args()
    if args.fill_fps_only:
        rows = fill_fps_on_clean(write=True)
    else:
        rows = fetch_all()
        # enrich fps from sensor overview pages (cached after fetch)
        maps = load_sensor_fps_maps_from_raw()
        # also parse any sensors HTML just written
        for p in RAW_DIR.glob("*sensors*.html"):
            fam = (
                "CA-SF"
                if "957345" in p.name
                else (
                    "CA-GX"
                    if "957327" in p.name
                    else ("CA-GV" if "959442" in p.name else None)
                )
            )
            if not fam:
                continue
            m = parse_balluff_sensor_fps_map(
                p.read_text(encoding="utf-8", errors="ignore")
            )
            if m:
                maps[fam] = m
        n = fill_fps_from_sensor_maps(rows, maps)
        n2 = apply_curated_fps(rows)
        print(f"[fps-fill] after scrape auto={n} curated={n2}", flush=True)
        write_outputs(rows)

    clean = json.loads((CLEAN_DIR / "matrixvision_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
