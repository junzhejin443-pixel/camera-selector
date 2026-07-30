"""
BlueVision (TECHNO HORIZON) multi-spectral prism camera adapter.

Source: https://www.bluevision.jp/en/products/camera/
Detail pages under /en/products/camera/detail/{id}

Usage:
  python -m scrapers.brands.bluevision.adapter
  python -m scrapers.brands.bluevision.adapter --from-cache
  python -m scrapers.brands.bluevision.adapter --linescan-only
  python -m scrapers.brands.bluevision.adapter --area-only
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

from scrapers.lib.normalize import parse_fps, parse_pixel_um, parse_resolution_hv  # noqa: E402

BASE = "https://www.bluevision.jp"
CAMERA_INDEX = f"{BASE}/en/products/camera/"

# Product detail IDs from official camera index (2026-07)
PRODUCTS: list[dict[str, Any]] = [
    # Line Scan – 4 Sensor
    {"id": 80, "model": "BVC6100LM", "scan": "line", "family": "4传感器棱镜线阵", "series": "BVC61xx", "hint": "4K RGB+NIR"},
    {"id": 79, "model": "BVC6200LM", "scan": "line", "family": "4传感器棱镜线阵", "series": "BVC62xx", "hint": "4K RGB+SWIR"},
    # Line Scan – 3 Sensor
    {"id": 87, "model": "BV-C5400CXP", "scan": "line", "family": "3传感器棱镜线阵", "series": "BV-C54xx", "hint": "4K RGB CXP"},
    {"id": 86, "model": "BVC5404LM", "scan": "line", "family": "3传感器棱镜线阵", "series": "BV-C54xx", "hint": "4K RGB"},
    {"id": 85, "model": "BVC5410LM", "scan": "line", "family": "3传感器棱镜线阵", "series": "BV-C54xx", "hint": "4K RGB high speed"},
    {"id": 83, "model": "BVC5204LM", "scan": "line", "family": "3传感器棱镜线阵", "series": "BV-C52xx", "hint": "2K RGB"},
    {"id": 81, "model": "BVC5210LM", "scan": "line", "family": "3传感器棱镜线阵", "series": "BV-C52xx", "hint": "2K RGB high speed"},
    # Line Scan – 2 Sensor
    {"id": 94, "model": "BVC3220LM", "scan": "line", "family": "2传感器棱镜线阵", "series": "BVC32xx", "hint": "1K dual SWIR"},
    {"id": 91, "model": "BVC3320LM", "scan": "line", "family": "2传感器棱镜线阵", "series": "BVC33xx", "hint": "2K polarized"},
    {"id": 90, "model": "BVC3340LM", "scan": "line", "family": "2传感器棱镜线阵", "series": "BVC33xx", "hint": "4K polarized"},
    # Line Scan – Single
    {"id": 102, "model": "BV-C3103", "scan": "line", "family": "单传感器线阵SWIR", "series": "BV-C31xx", "hint": "0.5K InGaAs"},
    {"id": 96, "model": "BV-C3110", "scan": "line", "family": "单传感器线阵SWIR", "series": "BV-C31xx", "hint": "1K InGaAs 40kHz"},
    {"id": 197, "model": "BVC3112GM", "scan": "line", "family": "单传感器线阵SWIR", "series": "BV-C31xx", "hint": "2K InGaAs"},
    {"id": 101, "model": "BV-C3105CL", "scan": "line", "family": "单传感器线阵SWIR", "series": "BV-C31xx", "hint": "0.5K rectangular"},
    # Area – 3 Sensor
    {"id": 106, "model": "BV-C8321CL", "scan": "area", "family": "3传感器棱镜面阵", "series": "BV-C83xx", "hint": "1.58MP RGB"},
    {"id": 186, "model": "BVC8360GC", "scan": "area", "family": "3传感器棱镜面阵", "series": "BV-C83xx", "hint": "5MP Bayer+NIR×2"},
    {"id": 105, "model": "BVC8350LC", "scan": "area", "family": "3传感器棱镜面阵", "series": "BV-C83xx", "hint": "5MP RGB CL"},
    {"id": 103, "model": "BVC8350GC", "scan": "area", "family": "3传感器棱镜面阵", "series": "BV-C83xx", "hint": "5MP RGB GigE"},
    {"id": 194, "model": "BVC8350LC-NIR", "scan": "area", "family": "3传感器棱镜面阵", "series": "BV-C83xx", "hint": "5MP RGB+NIR"},
    # Area – 2 Sensor
    {"id": 109, "model": "BV-C8220CL", "scan": "area", "family": "2传感器棱镜面阵", "series": "BV-C82xx", "hint": "Bayer+NIR"},
    {"id": 108, "model": "BV-C8225CL", "scan": "area", "family": "2传感器棱镜面阵", "series": "BV-C82xx", "hint": "BW+NIR"},
    {"id": 200, "model": "BVC8250GC", "scan": "area", "family": "2传感器棱镜面阵", "series": "BV-C82xx", "hint": "5MP dual VIS"},
    # Area – Single
    {"id": 191, "model": "BVC3160GC", "scan": "area", "family": "单传感器面阵SWIR", "series": "BV-C31xx", "hint": "5MP SWIR 10GigE"},
    {"id": 119, "model": "BV-C2900", "scan": "area", "family": "单传感器面阵SWIR", "series": "BV-C29xx", "hint": "VGA InGaAs Peltier"},
    {"id": 118, "model": "BV-C2901", "scan": "area", "family": "单传感器面阵SWIR", "series": "BV-C29xx", "hint": "VGA InGaAs air cool"},
    {"id": 117, "model": "BV-C2903", "scan": "area", "family": "单传感器面阵SWIR", "series": "BV-C29xx", "hint": "QVGA InGaAs"},
    # Unique
    {"id": 188, "model": "BVC2951U", "scan": "area", "family": "特殊相机", "series": "BV-C29xx", "hint": "NUV+VIS ESD"},
]

# Fallback specs from official detail pages (2026-07 bluevision.jp)
FALLBACK_SPECS: dict[str, dict[str, Any]] = {
    # Line – 4 sensor
    "BVC6100LM": {
        "res_w": 4096, "res_h": 1, "line_rate_khz": 18.03, "pixel_um": 7.0,
        "interface": "Camera Link", "wavelength": "400-1000nm", "sensors": 4, "mount": "M52",
    },
    "BVC6200LM": {
        "res_w": 4096, "res_h": 1, "line_rate_khz": 18.03, "pixel_um": 7.0,
        "interface": "Camera Link", "wavelength": "400-1680nm RGB+SWIR", "sensors": 4, "mount": "M52",
    },
    # Line – 3 sensor
    "BV-C5400CXP": {
        "res_w": 4096, "res_h": 1, "line_rate_khz": 18.03, "pixel_um": 7.0,
        "interface": "CXP", "wavelength": "400-700nm", "sensors": 3, "mount": "M52/F",
    },
    "BVC5404LM": {
        "res_w": 4096, "res_h": 1, "line_rate_khz": 18.03, "pixel_um": 7.0,
        "interface": "Camera Link", "wavelength": "400-700nm", "sensors": 3, "mount": "M52/F",
    },
    "BVC5410LM": {
        "res_w": 4096, "res_h": 1, "line_rate_khz": 34.602, "pixel_um": 7.0,
        "interface": "Camera Link", "wavelength": "400-700nm", "sensors": 3, "mount": "M52/F",
    },
    "BVC5204LM": {
        "res_w": 2048, "res_h": 1, "line_rate_khz": 32.05, "pixel_um": 14.0,
        "interface": "Camera Link", "wavelength": "400-700nm", "sensors": 3, "mount": "M52/F",
    },
    "BVC5210LM": {
        "res_w": 2048, "res_h": 1, "line_rate_khz": 64.308, "pixel_um": 14.0,
        "interface": "Camera Link", "wavelength": "400-700nm", "sensors": 3, "mount": "M52/F",
    },
    # Line – 2 sensor
    "BVC3220LM": {
        "res_w": 1024, "res_h": 1, "line_rate_khz": 40.0, "pixel_um": 12.5,
        "interface": "Camera Link", "wavelength": "900-1290nm & 1290-1600nm", "sensors": 2, "mount": "M52",
    },
    "BVC3320LM": {
        "res_w": 2048, "res_h": 1, "line_rate_khz": 64.308, "pixel_um": 14.0,
        "interface": "Camera Link", "wavelength": "400-700nm polarized", "sensors": 2, "mount": "M52",
    },
    "BVC3340LM": {
        "res_w": 4096, "res_h": 1, "line_rate_khz": 34.602, "pixel_um": 7.0,
        "interface": "Camera Link", "wavelength": "400-700nm polarized", "sensors": 2, "mount": "M52",
    },
    # Line – single SWIR
    "BV-C3103": {
        "res_w": 512, "res_h": 1, "line_rate_khz": 40.0, "pixel_um": 25.0,
        "interface": "Camera Link/GigE/USB", "wavelength": "900-1700nm", "sensors": 1, "mount": "C",
    },
    "BV-C3110": {
        "res_w": 1024, "res_h": 1, "line_rate_khz": 40.0, "pixel_um": 12.5,
        "interface": "Camera Link/GigE/USB", "wavelength": "900-1700nm", "sensors": 1, "mount": "C",
    },
    "BVC3112GM": {
        "res_w": 2048, "res_h": 1, "line_rate_khz": 40.0, "pixel_um": 12.5,
        "interface": "GigE", "wavelength": "900-1700nm", "sensors": 1, "mount": "M52",
    },
    "BV-C3105CL": {
        "res_w": 512, "res_h": 1, "line_rate_khz": 11.94, "pixel_um": 25.0,
        "interface": "Camera Link", "wavelength": "950-1700nm", "sensors": 1, "mount": "C",
    },
    # Area – 3 sensor
    "BV-C8321CL": {
        "res_w": 1440, "res_h": 1080, "fps": 51.0, "pixel_um": 3.45, "mp": 1.555,
        "interface": "Camera Link", "wavelength": "400-720nm", "sensors": 3,
        "optical_format": "1/2.9\"", "mount": "C",
    },
    "BVC8360GC": {
        "res_w": 2448, "res_h": 1840, "fps": 80.0, "pixel_um": 2.74, "mp": 4.504,
        "interface": "10GigE", "wavelength": "VIS+NIR1+NIR2", "sensors": 3,
        "optical_format": "1/1.8\"", "mount": "C",
    },
    "BVC8350LC": {
        "res_w": 2448, "res_h": 1840, "fps": 33.85, "pixel_um": 2.74, "mp": 4.504,
        "interface": "Camera Link", "wavelength": "400-720nm", "sensors": 3,
        "optical_format": "1/1.8\"", "mount": "C",
    },
    "BVC8350GC": {
        "res_w": 2448, "res_h": 1840, "fps": 72.6, "pixel_um": 2.74, "mp": 4.504,
        "interface": "10GigE", "wavelength": "400-720nm", "sensors": 3,
        "optical_format": "1/1.8\"", "mount": "C",
    },
    "BVC8350LC-NIR": {
        "res_w": 2448, "res_h": 1840, "fps": 33.85, "pixel_um": 2.74, "mp": 4.504,
        "interface": "Camera Link", "wavelength": "400-1000nm", "sensors": 3,
        "optical_format": "1/1.8\"", "mount": "C",
    },
    # Area – 2 sensor
    "BV-C8220CL": {
        "res_w": 1440, "res_h": 1080, "fps": 50.0, "pixel_um": 3.45, "mp": 1.555,
        "interface": "Camera Link", "wavelength": "400-630nm + 800-1000nm", "sensors": 2,
        "optical_format": "1/2.9\"", "mount": "C",
    },
    "BV-C8225CL": {
        "res_w": 1440, "res_h": 1080, "fps": 50.0, "pixel_um": 3.45, "mp": 1.555,
        "interface": "Camera Link", "wavelength": "400-630nm + 800-1000nm", "sensors": 2,
        "optical_format": "1/2.9\"", "mount": "C",
    },
    "BVC8250GC": {
        "res_w": 2448, "res_h": 1840, "fps": 80.0, "pixel_um": 2.74, "mp": 4.504,
        "interface": "10GigE", "wavelength": "570nm/655nm", "sensors": 2,
        "optical_format": "1/1.8\"", "mount": "C",
    },
    # Area – single SWIR / unique
    "BVC3160GC": {
        "res_w": 2560, "res_h": 2048, "fps": 61.6, "pixel_um": 3.45, "mp": 5.243,
        "interface": "10GigE", "wavelength": "400-1700nm", "sensors": 1,
        "optical_format": "1/1.4\"", "mount": "C",
    },
    "BV-C2900": {
        "res_w": 640, "res_h": 512, "fps": 62.0, "pixel_um": 20.0, "mp": 0.328,
        "interface": "Camera Link/GigE", "wavelength": "950-1700nm", "sensors": 1, "mount": "C",
    },
    "BV-C2901": {
        "res_w": 640, "res_h": 512, "fps": 62.0, "pixel_um": 20.0, "mp": 0.328,
        "interface": "Camera Link/GigE", "wavelength": "950-1700nm", "sensors": 1, "mount": "C",
    },
    "BV-C2903": {
        "res_w": 320, "res_h": 256, "fps": 226.0, "pixel_um": 20.0, "mp": 0.082,
        "interface": "Camera Link/GigE", "wavelength": "950-1700nm", "sensors": 1, "mount": "C",
    },
    "BVC2951U": {
        "res_w": 640, "res_h": 480, "fps": 59.94, "mp": 0.307,
        "interface": "USB3", "wavelength": "200-400nm NUV + 400-700nm VIS", "sensors": 2, "mount": "fixed 35mm",
    },
}

RAW_DIR = _ROOT / "storage" / "raw" / "bluevision"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
    }
)


def detail_url(pid: int) -> str:
    return f"{BASE}/en/products/camera/detail/{pid}"


def http_get(url: str, tries: int = 4) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50)
            if r.status_code == 200 and len(r.content) > 300:
                return r
            if r.status_code == 404:
                return None
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.6 + i * 0.4)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    parts: list[str] = []
    if "coaxpress" in low or "cxp" in low:
        parts.append("CXP")
    if "10gig" in low or "10gbase" in low or "sfp+" in low:
        parts.append("10GigE")
    elif "gigabit" in low or "gige" in low or "gig e" in s.lower():
        parts.append("GigE")
    if "cameralink" in low or "camera link" in s.lower() or "cl" == low:
        parts.append("Camera Link")
    if "usb3" in low or "usb 3" in s.lower() or "usb3.0" in low:
        parts.append("USB3")
    elif "usb" in low:
        parts.append("USB")
    if parts:
        return "/".join(dict.fromkeys(parts))
    return s[:50] if len(s) < 50 else None


def parse_line_rate(text: str) -> float | None:
    m = re.search(r"([\d.]+)\s*kHz", text, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"([\d,]+)\s*lines?/s", text, re.I)
    if m:
        return float(m.group(1).replace(",", "")) / 1000.0
    m = re.search(r"line\s*rate[^0-9]{0,20}([\d.]+)\s*k", text, re.I)
    if m:
        return float(m.group(1))
    return None


def parse_detail(html: str, meta: dict[str, Any], url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.find("h1")
    model = meta.get("model") or ""
    if title:
        t = title.get_text(" ", strip=True)
        # extract model-like token
        m = re.search(
            r"\b(BV-?C?\d+[A-Z0-9\-/]*|BVC\d+[A-Z0-9\-/]*)\b",
            t,
            re.I,
        )
        if m:
            model = m.group(1).replace(" ", "")
    # normalize model base (strip interface suffixes for primary SKU)
    model_base = re.sub(r"\s*/\s*", "/", model)
    model_base = model_base.split("/")[0].strip()
    # BV-C8321CL keep; BVC5410LM /LF → BVC5410LM
    model_base = re.sub(r"\s+", "", model_base)

    text = soup.get_text("\n", strip=True)
    features = ""
    for h in soup.find_all(["h2", "h3", "h4"]):
        if "feature" in h.get_text(" ", strip=True).lower():
            nxt = h.find_next_sibling()
            if nxt:
                features = nxt.get_text("\n", strip=True)
            break
    blob = text + "\n" + features

    # table values (order-based fallback on detail pages)
    table_vals: list[str] = []
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            table_vals.extend([c for c in cells if c and c != "Optics"])

    pixel_um = parse_pixel_um(blob)
    # res area: 1440（H） × 1080（V）
    res_w = res_h = None
    m_area = re.search(
        r"(\d{3,5})\s*[（(]?H[）)]?\s*[x×]\s*(\d{3,5})\s*[（(]?V[）)]?",
        blob.replace(",", ""),
        re.I,
    )
    if m_area:
        res_w, res_h = int(m_area.group(1)), int(m_area.group(2))
    # line pixels: 4096 pixels
    line_pix = None
    m_lp = re.search(r"(\d{3,5})\s*pixels?", blob, re.I)
    if m_lp and meta.get("scan") == "line":
        line_pix = int(m_lp.group(1))
        if not res_w:
            res_w = line_pix
            res_h = 1

    # fps
    fps = None
    m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", blob, re.I)
    if m_fps:
        fps = float(m_fps.group(1))
    # line rate
    line_rate = parse_line_rate(blob)

    iface = map_interface(blob)
    # mount
    mount = None
    m_mt = re.search(r"\b(C\s*mount|M52\s*mount|F\s*mount)\b", blob, re.I)
    if m_mt:
        mount = re.sub(r"\s+", " ", m_mt.group(1))

    # wavelength
    wavelength = None
    m_wl = re.search(
        r"(\d{3,4}\s*nm\s*[~\-～]\s*\d{3,4}\s*nm|\d{3,4}nm[~\-～]\d{3,4}nm)",
        blob,
        re.I,
    )
    if m_wl:
        wavelength = re.sub(r"\s+", "", m_wl.group(1))

    # sensors count from family text
    sensors_n = None
    m_s = re.search(r"(CMOS|InGaAs)\s*[×x]\s*(\d)", blob, re.I)
    if m_s:
        sensors_n = int(m_s.group(2))
    m_s2 = re.search(r"(\d)\s*[×x]\s*(?:CMOS|sensors?)", blob, re.I)
    if m_s2:
        sensors_n = int(m_s2.group(1))

    optical = None
    m_of = re.search(r"1/\s*[\d.]+\s*(?:inch)?|1/\d+\.\d+", blob, re.I)
    if m_of:
        optical = m_of.group(0).replace(" ", "")

    # merge fallback
    fb = FALLBACK_SPECS.get(model_base) or FALLBACK_SPECS.get(meta.get("model", "")) or {}
    if res_w is None:
        res_w = fb.get("res_w")
    if res_h is None:
        res_h = fb.get("res_h")
    if pixel_um is None:
        pixel_um = fb.get("pixel_um")
    if fps is None:
        fps = fb.get("fps")
    if line_rate is None:
        line_rate = fb.get("line_rate_khz")
    if not iface:
        iface = map_interface(fb.get("interface"))
    if not wavelength:
        wavelength = fb.get("wavelength")
    if sensors_n is None:
        sensors_n = fb.get("sensors")
    if not optical:
        optical = fb.get("optical_format")
    if not mount and fb.get("mount"):
        mount = fb.get("mount")

    mp = None
    if res_w and res_h and res_h > 1:
        mp = round(res_w * res_h / 1e6, 3)
    elif fb.get("mp"):
        mp = fb["mp"]

    return {
        "model": model_base,
        "model_raw": model,
        "_id": meta.get("id"),
        "_url": url,
        "_scan": meta.get("scan"),
        "_family": meta.get("family"),
        "_series": meta.get("series"),
        "_hint": meta.get("hint"),
        "res_w": res_w,
        "res_h": res_h,
        "pixel_um": pixel_um,
        "fps": fps,
        "line_rate_khz": line_rate,
        "interface": iface,
        "lens_mount": mount,
        "wavelength": wavelength,
        "sensors_n": sensors_n,
        "optical_format": optical,
        "mp": mp,
        "product_name": (title.get_text(" ", strip=True) if title else model_base)[:160],
        "shutter": "全局快门" if meta.get("scan") == "area" and "Global" in blob else (
            "全局快门" if "Global shutter" in blob else None
        ),
    }


def to_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    is_line = rec.get("_scan") == "line"
    res_w, res_h = rec.get("res_w"), rec.get("res_h")
    if is_line:
        res_text = f"{res_w}" if res_w else None
        if res_w:
            res_text = f"{res_w} pixels" if (res_h is None or res_h == 1) else f"{res_w}x{res_h}"
    else:
        res_text = f"{res_w}x{res_h}" if res_w and res_h else None

    remark_parts = []
    if rec.get("wavelength"):
        remark_parts.append(f"波长={rec['wavelength']}")
    if rec.get("sensors_n"):
        remark_parts.append(f"传感器数={rec['sensors_n']}")
    if rec.get("_hint"):
        remark_parts.append(rec["_hint"])

    color = "Multi-spectral"
    color_zh = "多光谱"
    fam = rec.get("_family") or ""
    if "SWIR" in fam or (rec.get("wavelength") or "").find("1700") >= 0:
        if "棱镜" not in fam and rec.get("sensors_n") == 1:
            color, color_zh = "SWIR", "SWIR"
    if "偏振" in fam or "Polar" in (rec.get("_hint") or ""):
        color, color_zh = "Polarization", "偏振"
    if "RGB" in (rec.get("_hint") or "") and "NIR" not in (rec.get("_hint") or ""):
        color, color_zh = "RGB", "RGB三线"

    row: dict[str, Any] = {
        "model": rec.get("model"),
        "brand": "BlueVision",
        "brand_en": "BlueVision / TECHNO HORIZON",
        "series": rec.get("_series"),
        "category": "线阵" if is_line else "面阵工业相机",
        "product_name": rec.get("product_name") or rec.get("model"),
        "family": rec.get("_family"),
        "sensor": None,
        "sensor_raw": (
            f"{rec['sensors_n']}x sensor prism" if rec.get("sensors_n") and rec["sensors_n"] > 1
            else ("InGaAs" if "SWIR" in fam or "InGaAs" in (rec.get("_hint") or "") else None)
        ),
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": res_h if not is_line or (res_h and res_h > 1) else (1 if res_w else None),
        "res_text": res_text,
        "pixel_um": rec.get("pixel_um"),
        "optical_format": rec.get("optical_format"),
        "shutter": rec.get("shutter"),
        "color": color,
        "color_zh": color_zh,
        "mp": rec.get("mp"),
        "fps": rec.get("fps") if not is_line else None,
        "fps_text": f"{rec['fps']} fps" if rec.get("fps") and not is_line else None,
        "max_fps": None,
        "line_rate_khz": rec.get("line_rate_khz") if is_line else None,
        "line_rate_text": f"{rec['line_rate_khz']}kHz" if rec.get("line_rate_khz") and is_line else None,
        "interface": rec.get("interface"),
        "lens_mount": rec.get("lens_mount"),
        "qe": None,
        "read_noise": None,
        "dark_current": None,
        "url": rec.get("_url"),
        "docs_url": None,
        "source": rec.get("_url") or CAMERA_INDEX,
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remark_parts) if remark_parts else None,
    }
    if is_line:
        row["scan_type"] = "line-scan"
        row["category"] = "线阵"
    return row


def discover_and_fetch() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages_dir = RAW_DIR / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    products: list[dict[str, Any]] = []
    for p in PRODUCTS:
        url = detail_url(int(p["id"]))
        print(f"[detail] {p['model']} id={p['id']}", flush=True)
        r = http_get(url)
        if not r:
            # fallback only
            rec = {
                "model": p["model"],
                "_id": p["id"],
                "_url": url,
                "_scan": p["scan"],
                "_family": p["family"],
                "_series": p["series"],
                "_hint": p.get("hint"),
                **{k: v for k, v in (FALLBACK_SPECS.get(p["model"]) or {}).items()
                   if k in ("res_w", "res_h", "fps", "line_rate_khz", "pixel_um", "interface", "wavelength", "sensors", "optical_format", "mp")},
            }
            if "sensors" in rec:
                rec["sensors_n"] = rec.pop("sensors")
            if "wavelength" in rec:
                pass
            products.append(rec)
            print("  fallback", flush=True)
            continue
        (pages_dir / f"detail_{p['id']}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        rec = parse_detail(r.text, p, url)
        products.append(rec)
        print(
            f"  -> {rec.get('model')} res={rec.get('res_w')}x{rec.get('res_h')} "
            f"fps/line={rec.get('fps') or rec.get('line_rate_khz')}",
            flush=True,
        )
        time.sleep(0.35)

    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    area, line = [], []
    for rec in products:
        row = to_row(rec, scraped_at)
        if rec.get("_scan") == "line":
            line.append(row)
        else:
            area.append(row)
    print(f"[fetch] area={len(area)} line={len(line)}", flush=True)
    return area, line


def load_from_cache() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_products.json"
    if not path.exists():
        # rebuild from PRODUCTS + FALLBACK
        products = []
        for p in PRODUCTS:
            fb = FALLBACK_SPECS.get(p["model"]) or {}
            rec = {
                "model": p["model"],
                "_id": p["id"],
                "_url": detail_url(int(p["id"])),
                "_scan": p["scan"],
                "_family": p["family"],
                "_series": p["series"],
                "_hint": p.get("hint"),
                "res_w": fb.get("res_w"),
                "res_h": fb.get("res_h"),
                "fps": fb.get("fps"),
                "line_rate_khz": fb.get("line_rate_khz"),
                "pixel_um": fb.get("pixel_um"),
                "interface": map_interface(fb.get("interface")) if fb.get("interface") else None,
                "wavelength": fb.get("wavelength"),
                "sensors_n": fb.get("sensors"),
                "optical_format": fb.get("optical_format"),
                "lens_mount": fb.get("mount"),
                "mp": fb.get("mp"),
                "product_name": p["model"],
            }
            products.append(rec)
        (RAW_DIR).mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8")
    products = json.loads(path.read_text(encoding="utf-8"))
    # reparse html if present
    pages_dir = RAW_DIR / "pages"
    area, line = [], []
    for rec in products:
        pid = rec.get("_id")
        html_path = pages_dir / f"detail_{pid}.html" if pid else None
        if html_path and html_path.exists():
            meta = {
                "id": pid,
                "model": rec.get("model"),
                "scan": rec.get("_scan"),
                "family": rec.get("_family"),
                "series": rec.get("_series"),
                "hint": rec.get("_hint"),
            }
            rec = parse_detail(
                html_path.read_text(encoding="utf-8", errors="replace"),
                meta,
                rec.get("_url") or detail_url(int(pid)),
            )
        row = to_row(rec, scraped_at)
        if rec.get("_scan") == "line":
            line.append(row)
        else:
            area.append(row)
    print(f"[cache] area={len(area)} line={len(line)}", flush=True)
    return area, line


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "fps", "line_rate_khz", "pixel_um", "interface", "url")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    return sorted(best.values(), key=lambda x: (x.get("family") or "", x.get("model") or ""))


def write_xlsx(rows: list[dict[str, Any]], prefix: str, title: str, desk_name: str) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("fps", "满幅帧率"),
        ("line_rate_khz", "线频_kHz"),
        ("line_rate_text", "线频原文"),
        ("interface", "接口"),
        ("shutter", "快门"),
        ("color", "颜色"),
        ("lens_mount", "镜头接口"),
        ("sensor_raw", "传感器原文"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for col, (_, name) in enumerate(cols, 1):
        cell = ws.cell(1, col, name)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
    for ri, row in enumerate(rows, 2):
        for ci, (key, _) in enumerate(cols, 1):
            cell = ws.cell(ri, ci, row.get(key))
            cell.border = thin
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    for col in range(1, len(cols) + 1):
        letter = get_column_letter(col)
        maxlen = max(
            (len(str(ws.cell(r, col).value or "")) for r in range(1, len(rows) + 2)),
            default=8,
        )
        ws.column_dimensions[letter].width = min(max(maxlen + 2, 8), 48)
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    xpath = CLEAN_DIR / f"{prefix}.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / desk_name
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop: {e}", flush=True)


def write_bundle(rows: list[dict[str, Any]], prefix: str, title: str, desk_name: str) -> None:
    rows = dedupe(rows)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    jpath = CLEAN_DIR / f"{prefix}.json"
    cpath = CLEAN_DIR / f"{prefix}.csv"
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
    write_xlsx(rows, prefix, title, desk_name)
    print(f"[series] {prefix}", dict(Counter(r.get("series") for r in rows)), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="BlueVision camera scraper")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--linescan-only", action="store_true")
    ap.add_argument("--area-only", action="store_true")
    args = ap.parse_args()
    if args.from_cache:
        area, line = load_from_cache()
    else:
        area, line = discover_and_fetch()
    if args.linescan_only:
        area = []
    if args.area_only:
        line = []
    if area:
        write_bundle(area, "bluevision_cameras", "BlueVision面阵", "BlueVision_面阵相机列表.xlsx")
    if line:
        write_bundle(
            line,
            "bluevision_linescan_cameras",
            "BlueVision线阵",
            "BlueVision_线阵相机列表.xlsx",
        )
    print(f"[done] area={len(area)} line={len(line)}", flush=True)


if __name__ == "__main__":
    main()
