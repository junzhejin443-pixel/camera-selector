"""
Raptor Photonics scientific / VIS-SWIR / EMCCD / X-Ray camera adapter.

Source: https://www.raptorphotonics.com/products/ and product-type pages.

Usage:
  python -m scrapers.brands.raptor.adapter
  python -m scrapers.brands.raptor.adapter --from-cache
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

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

BASE = "https://www.raptorphotonics.com"
RAW_DIR = _ROOT / "storage" / "raw" / "raptor"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Curated from official product-type listings (2026-07)
PRODUCTS: list[dict[str, Any]] = [
    # eSWIR
    {
        "model": "Kestrel 640 eSWIR",
        "slug": "owl-eswir-640",
        "series": "Kestrel",
        "family": "eSWIR",
        "tech": "T2SL eSWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.9-2.5um",
        "interface": None,
        "fps": None,
        "read_noise": None,
        "sensor": "IRNova T2SL",
        "hint": "Stirling cool eSWIR",
    },
    {
        "model": "Ninox eSWIR 640",
        "slug": "ninox-eswir-640",
        "series": "Ninox",
        "family": "eSWIR",
        "tech": "T2SL eSWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.9-2.5um",
        "interface": None,
        "fps": 98.0,
        "shutter": "全局快门",
        "read_noise": None,
        "sensor": "T2SL eSWIR",
        "hint": "vacuum -100C; 98Hz GS",
    },
    # Owl VIS-SWIR / SWIR
    {
        "model": "Owl 2560",
        "slug": "owl-2560",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 2560,
        "res_h": 2048,
        "pixel_um": 3.45,
        "mp": 5.243,
        "wavelength": "0.4-1.7um",
        "interface": "CXP",
        "fps": 60.0,
        "optical_format": "1/1.4\"",
        "sensor": "InGaAs",
        "hint": "5.2MP QUAD SXGA CXP",
    },
    {
        "model": "Owl 1280",
        "slug": "owl-1280",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 1280,
        "res_h": 1024,
        "pixel_um": 10.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link/GigE/HD-SDI/MIPI",
        "fps": 60.0,
        "read_noise": 28.0,
        "sensor": "InGaAs SCD",
        "hint": "HD VIS-SWIR; 10-60Hz",
    },
    {
        "model": "Owl 640P",
        "slug": "owl-640p",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 10.0,
        "wavelength": "0.6-1.7um",
        "interface": None,
        "optical_format": "1/2\"",
        "sensor": "InGaAs",
        "hint": "pulsed laser detection",
    },
    {
        "model": "Owl 640 II",
        "slug": "owl-640-ii",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "read_noise": 50.0,
        "sensor": "InGaAs SCD",
        "hint": "standard VIS-SWIR",
    },
    {
        "model": "Owl 640 N",
        "slug": "owl-640-n",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "read_noise": 18.0,
        "sensor": "InGaAs",
        "hint": "ultra low noise 18e-",
    },
    {
        "model": "Owl 640 T",
        "slug": "owl-640-t",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 10.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "optical_format": "1/2\"",
        "read_noise": 50.0,
        "sensor": "InGaAs",
        "hint": "1/2 inch 10um OEM",
    },
    {
        "model": "Owl 640 M",
        "slug": "owl-640-m",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "sensor": "InGaAs",
        "hint": "TEC-less SWaP <2.5W",
    },
    {
        "model": "Owl 640 A",
        "slug": "owl-640-a",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.6-1.7um",
        "interface": "Analog",
        "sensor": "InGaAs SCD",
        "hint": "analog output",
    },
    {
        "model": "Owl 640 S",
        "slug": "owl-640-s",
        "series": "Owl",
        "family": "SWIR",
        "tech": "InGaAs SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.9-1.7um",
        "interface": "Camera Link",
        "fps": 300.0,
        "read_noise": 50.0,
        "sensor": "InGaAs",
        "hint": "300Hz full; ROI to 30.2kHz",
    },
    {
        "model": "Owl 320 HS",
        "slug": "owl-320-hs",
        "series": "Owl",
        "family": "VIS-SWIR",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 320,
        "res_h": 256,
        "pixel_um": None,
        "wavelength": "0.9-1.7um",
        "interface": "Camera Link",
        "sensor": "InGaAs",
        "hint": "compact high speed VIS-SWIR",
    },
    # Ninox cooled scientific SWIR
    {
        "model": "Ninox 640 SU",
        "slug": "ninox-640-su",
        "series": "Ninox",
        "family": "科学SWIR深冷",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "read_noise": 40.0,
        "sensor": "InGaAs",
        "hint": "vacuum -80C; dark <300e/p/s",
    },
    {
        "model": "Ninox 1280",
        "slug": "ninox-1280",
        "series": "Ninox",
        "family": "科学SWIR深冷",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 1280,
        "res_h": 1024,
        "pixel_um": 10.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "read_noise": 50.0,
        "sensor": "InGaAs SCD",
        "hint": "HD cooled -15C",
    },
    {
        "model": "Ninox 640 II",
        "slug": "ninox-640-ii",
        "series": "Ninox",
        "family": "科学SWIR深冷",
        "tech": "InGaAs VIS-SWIR",
        "res_w": 640,
        "res_h": 512,
        "pixel_um": 15.0,
        "wavelength": "0.6-1.7um",
        "interface": "Camera Link",
        "read_noise": 18.0,
        "sensor": "InGaAs",
        "hint": "cooled -15C; 18e- HG",
    },
    # Scientific CCD
    {
        "model": "Eagle 47-10",
        "slug": "eagle-1mp",
        "series": "Eagle",
        "family": "科学CCD",
        "tech": "CCD",
        "res_w": 1024,
        "res_h": 1024,
        "pixel_um": 13.0,
        "mp": 1.049,
        "wavelength": "UV-NIR",
        "interface": "Camera Link",
        "read_noise": 2.3,
        "sensor": "Teledyne e2v CCD47-10",
        "hint": "PentaVac -90C; QE>90%@525nm",
    },
    {
        "model": "Eagle 42-40",
        "slug": "eagle4mp-ccd",
        "series": "Eagle",
        "family": "科学CCD",
        "tech": "CCD",
        "res_w": 2048,
        "res_h": 2048,
        "pixel_um": 13.5,
        "mp": 4.194,
        "wavelength": "UV-NIR",
        "interface": "Camera Link",
        "read_noise": 2.3,
        "sensor": "Teledyne e2v CCD42-40",
        "hint": "PentaVac -90C 4MP",
    },
    # EMCCD
    {
        "model": "Hawk 252",
        "slug": "hawk-252",
        "series": "Hawk",
        "family": "EMCCD",
        "tech": "EMCCD",
        "res_w": 1280,
        "res_h": 1024,
        "pixel_um": 8.0,
        "mp": 1.311,
        "wavelength": "0.3-1.1um",
        "interface": "Camera Link",
        "sensor": "Back-illuminated EMCCD",
        "hint": "HD EMCCD; QE>95%@600nm",
    },
    # X-Ray
    {
        "model": "Eagle XV",
        "slug": "eagle-xv",
        "series": "Eagle",
        "family": "X-Ray",
        "tech": "CCD X-Ray",
        "res_w": None,
        "res_h": None,
        "pixel_um": None,
        "wavelength": "X-Ray",
        "interface": "Camera Link",
        "sensor": "e2v BI/DD uncoated",
        "hint": "in-vacuum direct X-Ray; multi-res options",
    },
    {
        "model": "Eagle XO",
        "slug": "eagle-xo",
        "series": "Eagle",
        "family": "X-Ray",
        "tech": "CCD X-Ray",
        "res_w": None,
        "res_h": None,
        "pixel_um": None,
        "wavelength": "X-Ray",
        "interface": "Camera Link",
        "sensor": "e2v FI/BI/DD",
        "hint": "open-front direct X-Ray",
    },
]

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def product_url(slug: str) -> str:
    return f"{BASE}/products/{slug}/"


def http_get(url: str, tries: int = 4) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 400:
                return r
            if r.status_code == 404:
                return None
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.5 + i * 0.4)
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
    if "10gig" in low:
        parts.append("10GigE")
    elif "gige" in low or "gigabit" in low:
        parts.append("GigE")
    if "cameralink" in low or "camera link" in s.lower() or "cameralink" in low:
        parts.append("Camera Link")
    if "hd-sdi" in low or "hdsdi" in low or "sdi" in low:
        parts.append("HD-SDI")
    if "mipi" in low:
        parts.append("MIPI")
    if "analog" in low or "analogue" in low:
        parts.append("Analog")
    if "usb3" in low or "usb 3" in s.lower():
        parts.append("USB3")
    elif "usb" in low:
        parts.append("USB")
    if parts:
        return "/".join(dict.fromkeys(parts))
    return s[:60]


def enrich_from_html(html: str, meta: dict[str, Any]) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    rec = dict(meta)

    m_res = re.search(
        r"(\d{3,5})\s*[x×]\s*(\d{3,5})",
        text.replace(",", ""),
        re.I,
    )
    if m_res and not rec.get("res_w"):
        rec["res_w"] = int(m_res.group(1))
        rec["res_h"] = int(m_res.group(2))

    m_pix = re.search(r"(\d+(?:\.\d+)?)\s*[µμu]m", text, re.I)
    if m_pix and not rec.get("pixel_um"):
        rec["pixel_um"] = float(m_pix.group(1))

    m_fps = re.search(
        r"(?:up to|upto|full frame|full resolution)[^\d]{0,20}(\d+(?:\.\d+)?)\s*(?:Hz|fps)",
        text,
        re.I,
    )
    if not m_fps:
        m_fps = re.search(r"(\d+(?:\.\d+)?)\s*(?:Hz|fps)\s*(?:full|in full)", text, re.I)
    if m_fps and not rec.get("fps"):
        rec["fps"] = float(m_fps.group(1))

    if not rec.get("interface"):
        rec["interface"] = map_interface(text)

    m_rn = re.search(r"(?:readout noise|read noise)[^\d]{0,30}<?\s*(\d+(?:\.\d+)?)\s*e", text, re.I)
    if m_rn and not rec.get("read_noise"):
        rec["read_noise"] = float(m_rn.group(1))

    m_wl = re.search(
        r"(0?\.\d+)\s*[µμu]?m\s*(?:to|–|-|~)\s*(0?\.\d+|[12]\.?\d*)\s*[µμu]?m",
        text,
        re.I,
    )
    if m_wl and not rec.get("wavelength"):
        rec["wavelength"] = f"{m_wl.group(1)}-{m_wl.group(2)}um"

    title = soup.find("h1")
    if title:
        rec["product_name"] = title.get_text(" ", strip=True)[:160]
    return rec


def to_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    res_w, res_h = rec.get("res_w"), rec.get("res_h")
    mp = rec.get("mp")
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 3)

    fam = rec.get("family") or ""
    tech = rec.get("tech") or ""
    if "X-Ray" in fam or "X-Ray" in tech:
        color, color_zh = "X-Ray", "X射线"
        category = "科学相机"
    elif "EMCCD" in fam or "EMCCD" in tech:
        color, color_zh = "EMCCD", "EMCCD"
        category = "科学相机"
    elif "CCD" in tech and "X-Ray" not in tech:
        color, color_zh = "Mono", "科学CCD"
        category = "科学相机"
    elif "eSWIR" in fam or "eSWIR" in tech:
        color, color_zh = "eSWIR", "eSWIR"
        category = "科学相机"
    elif "SWIR" in fam or "SWIR" in tech or "InGaAs" in tech:
        color, color_zh = "SWIR", "SWIR/VIS-SWIR"
        category = "科学相机"
    else:
        color, color_zh = "Scientific", "科学"
        category = "科学相机"

    iface = map_interface(rec.get("interface")) if rec.get("interface") else None
    if not iface and rec.get("interface"):
        iface = str(rec["interface"])

    remarks = []
    if rec.get("wavelength"):
        remarks.append(f"波长={rec['wavelength']}")
    if rec.get("read_noise") is not None:
        remarks.append(f"读出噪声={rec['read_noise']}e-")
    if rec.get("hint"):
        remarks.append(rec["hint"])
    if tech:
        remarks.append(tech)

    return {
        "model": rec.get("model"),
        "brand": "Raptor",
        "brand_en": "Raptor Photonics",
        "series": rec.get("series"),
        "category": category,
        "product_name": rec.get("product_name") or rec.get("model"),
        "family": fam,
        "sensor": rec.get("sensor"),
        "sensor_raw": rec.get("sensor") or tech,
        "chip_vendor_guess": (
            "Teledyne e2v"
            if rec.get("sensor") and "e2v" in str(rec.get("sensor")).lower()
            else ("SCD" if rec.get("sensor") and "SCD" in str(rec.get("sensor")) else None)
        ),
        "res_w": res_w,
        "res_h": res_h,
        "res_text": f"{res_w}x{res_h}" if res_w and res_h else None,
        "pixel_um": rec.get("pixel_um"),
        "optical_format": rec.get("optical_format"),
        "shutter": rec.get("shutter"),
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": rec.get("fps"),
        "fps_text": f"{rec['fps']} fps" if rec.get("fps") else None,
        "max_fps": None,
        "interface": iface,
        "lens_mount": rec.get("lens_mount") or ("C" if "Eagle" in (rec.get("series") or "") else None),
        "qe": None,
        "read_noise": rec.get("read_noise"),
        "dark_current": None,
        "url": rec.get("url") or product_url(rec.get("slug") or ""),
        "docs_url": None,
        "source": rec.get("url") or product_url(rec.get("slug") or ""),
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remarks) if remarks else None,
    }


def build_from_catalog(scrape: bool = False) -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages = RAW_DIR / "pages"
    pages.mkdir(parents=True, exist_ok=True)

    products: list[dict[str, Any]] = []
    for p in PRODUCTS:
        rec = dict(p)
        rec["url"] = product_url(p["slug"])
        if scrape:
            print(f"[detail] {p['model']}", flush=True)
            r = http_get(rec["url"])
            if r:
                (pages / f"{p['slug']}.html").write_text(
                    r.text[:800000], encoding="utf-8", errors="replace"
                )
                rec = enrich_from_html(r.text, rec)
                print(
                    f"  -> res={rec.get('res_w')}x{rec.get('res_h')} fps={rec.get('fps')}",
                    flush=True,
                )
            else:
                print("  fallback catalog", flush=True)
            time.sleep(0.3)
        products.append(rec)

    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = [to_row(rec, scraped_at) for rec in products]
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_products.json"
    if not path.exists():
        return build_from_catalog(scrape=False)
    products = json.loads(path.read_text(encoding="utf-8"))
    pages = RAW_DIR / "pages"
    rows = []
    for rec in products:
        slug = rec.get("slug")
        html_path = pages / f"{slug}.html" if slug else None
        if html_path and html_path.exists():
            rec = enrich_from_html(
                html_path.read_text(encoding="utf-8", errors="replace"), rec
            )
        rows.append(to_row(rec, scraped_at))
    print(f"[cache] {len(rows)} models", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", " ", (r.get("model") or "").strip().upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "fps", "pixel_um", "interface", "url", "read_noise")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    return sorted(
        best.values(),
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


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
        ("interface", "接口"),
        ("shutter", "快门"),
        ("color", "颜色/波段"),
        ("sensor_raw", "传感器原文"),
        ("read_noise", "读出噪声_e"),
        ("lens_mount", "镜头接口"),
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
    try:
        write_xlsx(rows, prefix, title, desk_name)
    except Exception as e:
        print(f"[warn] openpyxl xlsx failed: {e}", flush=True)
        _write_ssml(rows, CLEAN_DIR / f"{prefix}.xlsx")
        try:
            _write_ssml(rows, DESKTOP / desk_name)
        except Exception as de:
            print(f"[warn] desktop ssml: {de}", flush=True)
    print(f"[series] {dict(Counter(r.get('series') for r in rows))}", flush=True)


def _write_ssml(rows: list[dict[str, Any]], path: Path) -> None:
    from xml.sax.saxutils import escape

    keys = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("fps", "满幅帧率"),
        ("interface", "接口"),
        ("color", "颜色/波段"),
        ("sensor_raw", "传感器"),
        ("read_noise", "读出噪声_e"),
        ("url", "产品页"),
        ("remark", "备注"),
    ]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '<Worksheet ss:Name="Raptor"><Table>',
        "<Row>",
    ]
    for _, name in keys:
        lines.append(f'<Cell><Data ss:Type="String">{escape(name)}</Data></Cell>')
    lines.append("</Row>")
    for r in rows:
        lines.append("<Row>")
        for k, _ in keys:
            v = r.get(k)
            if v is None or v == "":
                lines.append("<Cell/>")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                lines.append(f'<Cell><Data ss:Type="Number">{v}</Data></Cell>')
            else:
                lines.append(f'<Cell><Data ss:Type="String">{escape(str(v))}</Data></Cell>')
        lines.append("</Row>")
    lines.append("</Table></Worksheet></Workbook>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[out ssml] {path}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Raptor Photonics camera scraper")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()
    if args.from_cache:
        rows = load_from_cache()
    else:
        try:
            rows = build_from_catalog(scrape=True)
        except Exception as e:
            print(f"[warn] live scrape failed: {e}; using catalog", flush=True)
            rows = build_from_catalog(scrape=False)
    write_bundle(rows, "raptor_cameras", "Raptor", "Raptor_相机列表.xlsx")
    print(f"[done] {len(rows)} models", flush=True)


if __name__ == "__main__":
    main()
