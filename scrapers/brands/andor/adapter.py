"""
Andor (Oxford Instruments) scientific area-scan camera adapter.

Source: andor.oxinst.com product specification tables.

Usage:
  python -m scrapers.brands.andor.adapter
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

BASE = "https://andor.oxinst.com"
RAW_DIR = _ROOT / "storage" / "raw" / "andor"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Curated leaf product pages (imaging cameras)
PRODUCT_URLS = [
    f"{BASE}/products/scmos-camera-series/marana-scmos",
    f"{BASE}/products/scmos-camera-series/marana-x-scmos",
    f"{BASE}/products/scmos-camera-series/cb2-scmos-series",
    f"{BASE}/products/scmos-camera-series/sona-scmos",
    f"{BASE}/products/scmos-camera-series/zl41-cell-scmos",
    f"{BASE}/products/scmos-camera-series/zl41-wave-scmos",
    f"{BASE}/products/scmos-camera-series/zyla-hf-scmos",
    f"{BASE}/products/scmos-camera-series/balor-scmos",
    f"{BASE}/products/ixon-emccd-camera-series/ixon-ultra-888",
    f"{BASE}/products/ixon-emccd-camera-series/ixon-ultra-897",
    f"{BASE}/products/ixon-emccd-camera-series/ixon-blue-888-emccd",
    f"{BASE}/products/ixon-emccd-camera-series/ixon-blue-897-emccd",
    f"{BASE}/products/ixon-emccd-camera-series/ixon-life-888",
    f"{BASE}/products/ixon-emccd-camera-series/ixon-life-897",
    f"{BASE}/products/intensified-camera-series/istar-scmos",
    f"{BASE}/products/intensified-camera-series/istar-340t",
    f"{BASE}/products/intensified-camera-series/istar-334t",
    f"{BASE}/products/intensified-camera-series/istar-320t",
]

HUBS = [
    f"{BASE}/products/scmos-camera-series",
    f"{BASE}/products/scmos-for-life-science",
    f"{BASE}/products/scmos-for-physical-science-and-astronomy",
    f"{BASE}/products/ixon-emccd-cameras-for-life-science",
    f"{BASE}/products/istar-intensified-cameras",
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


def http_get(url: str, tries: int = 4, timeout: int = 55) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200:
                return r
            if r.status_code == 404:
                return None
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    print(f"  [warn] GET failed {url}: {last}", flush=True)
    return None


def discover_urls() -> list[str]:
    found: set[str] = set(PRODUCT_URLS)
    for hub in HUBS:
        r = http_get(hub)
        if not r:
            continue
        for m in re.finditer(r'href="([^"]+)"', r.text):
            full = urljoin(r.url, m.group(1)).split("?")[0].split("#")[0].rstrip("/")
            if re.search(
                r"/products/(scmos-camera-series|ixon-emccd-camera-series|"
                r"intensified-camera-series)/[a-z0-9][a-z0-9\-]+$",
                full,
                re.I,
            ):
                found.add(full)
        time.sleep(0.2)
    urls = sorted(found)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "product_urls.json").write_text(json.dumps(urls, indent=2), encoding="utf-8")
    print(f"[discover] {len(urls)} product pages", flush=True)
    return urls


def series_from_name(name: str, slug: str) -> str:
    n = (name or "").upper()
    if "MARANA-X" in n or "MARANA X" in n or "marana-x" in slug:
        return "Marana-X"
    if "MARANA" in n or "marana" in slug:
        return "Marana"
    if "SONA" in n or "sona" in slug:
        return "Sona"
    if "ZL41" in n or "zl41" in slug:
        return "ZL41"
    if "CB2" in n or "cb2" in slug:
        return "CB2"
    if "ZYLA" in n or "zyla" in slug:
        return "Zyla"
    if "BALOR" in n or "balor" in slug:
        return "Balor"
    if "IXON" in n or "ixon" in slug:
        return "iXon"
    if "ISTAR" in n or "istar" in slug:
        return "iStar"
    if "IKON" in n or "ikon" in slug:
        return "iKon"
    if "C-RED" in n or "CRED" in n or "c-red" in slug:
        return "C-RED"
    return slug.replace("-scmos", "").replace("-series", "").replace("-", " ").title()


def category_from(name: str, slug: str) -> str:
    blob = f"{name} {slug}".lower()
    if "emccd" in blob or "ixon" in blob:
        return "EMCCD"
    if "istar" in blob or "intensif" in blob:
        return "Intensified"
    if "swir" in blob or "c-red" in blob or "cred" in blob:
        return "SWIR"
    if "scmos" in blob or any(k in blob for k in ("sona", "marana", "zyla", "zl41", "cb2", "balor")):
        return "sCMOS"
    if "ccd" in blob or "ikon" in blob:
        return "CCD"
    return "Scientific"


def map_interface(text: str | None) -> str | None:
    if not text:
        return None
    blob = text.upper()
    parts: list[str] = []
    if "COAXPRESS" in blob or "CXP" in blob:
        parts.append("CXP")
    if "CAMERALINK" in blob or re.search(r"\bCL\b", blob):
        parts.append("CL")
    if "USB 3" in text or "USB3" in blob:
        parts.append("USB3")
    if "GIGE" in blob:
        parts.append("GigE")
    if "PCIE" in blob or "PCI-E" in blob:
        parts.append("PCIe")
    if "CAMERA LINK HS" in blob or "CLHS" in blob:
        parts.append("CLHS")
    if not parts:
        return None
    return " / ".join(dict.fromkeys(parts))


def parse_sensor(text: str | None) -> tuple[str | None, str | None, str | None]:
    if not text:
        return None, None, None
    s = text.strip()
    m = re.search(
        r"(GSENSE\s*\d+[A-Z0-9-]*|IMX\d{3,}[A-Z0-9-]*|GMAX\d+[\w-]*|"
        r"CCD\d+|e2v[\w\s-]+)",
        s,
        re.I,
    )
    pn = None
    if m:
        pn = re.sub(r"\s+", "", m.group(1))
        pn = re.sub(r"(?i)^gsense", "GSENSE", pn)
    vendor = None
    low = s.lower()
    if "gpixel" in low:
        vendor = "Gpixel"
    elif "sony" in low:
        vendor = "Sony"
    elif "e2v" in low:
        vendor = "Teledyne e2v"
    elif pn:
        vendor = guess_sensor_vendor(pn)
    return pn, vendor, s[:80]


def parse_resolution_cell(text: str) -> tuple[int | None, int | None, str | None, float | None]:
    """Return res_w, res_h, res_text, mp from array size cell."""
    if not text:
        return None, None, None, None
    t = text.replace("×", "x").replace("*", "x")
    # 2048 (W) x 2048 (H) 4.2 Megapixel
    m = re.search(r"(\d{3,5})\s*(?:\(W\))?\s*[x×]\s*(\d{3,5})\s*(?:\(H\))?", t, re.I)
    res_w = res_h = res_text = None
    if m:
        res_w, res_h = int(m.group(1)), int(m.group(2))
        res_text = f"{res_w}x{res_h}"
    mp = None
    m2 = re.search(r"([\d.]+)\s*Mega\s*pixel", t, re.I)
    if m2:
        mp = float(m2.group(1))
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    return res_w, res_h, res_text, mp


def parse_pixel_cell(text: str) -> float | None:
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:x\s*\d+(?:\.\d+)?)?\s*(?:μm|um|µm)", text, re.I)
    if m:
        return float(m.group(1))
    return parse_pixel_um(text)


def parse_fps_from_text(text: str) -> float | None:
    if not text:
        return None
    # take highest fps mentioned
    nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*fps", text, re.I)]
    if nums:
        return max(nums)
    return parse_fps(text)


def parse_columnar_spec_table(table, page_url: str, slug: str) -> list[dict[str, Any]]:
    """Tables where first column is parameter, other columns are models."""
    rows = table.find_all("tr")
    if len(rows) < 3:
        return []
    # find header row with model names
    header_idx = None
    headers: list[str] = []
    for i, tr in enumerate(rows[:5]):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if not cells:
            continue
        # "Model" | "Marana 4.2B-11" | "Marana 4.2B-6"
        if cells[0].lower() in {"model", "key specifications", "feature", ""} or any(
            re.search(r"Marana|Sona|ZL41|CB2|iXon|iStar|Zyla|Balor", c, re.I) for c in cells[1:]
        ):
            if len(cells) >= 2 and any(len(c) > 2 for c in cells[1:]):
                headers = cells
                header_idx = i
                break
    if header_idx is None or len(headers) < 2:
        return []

    models = []
    for h in headers[1:]:
        h = re.sub(r"\s+", " ", h).strip()
        if h and h.lower() not in {"benefit", "description"}:
            models.append(h)
    if not models:
        return []

    # collect param -> list of values per model col
    params: dict[str, list[str]] = {}
    for tr in rows[header_idx + 1 :]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if not cells:
            continue
        key = cells[0].strip()
        if not key or key.lower() in {"feature", "benefit"}:
            continue
        vals = cells[1 : 1 + len(models)]
        while len(vals) < len(models):
            vals.append(vals[-1] if vals else "")
        params[key] = vals[: len(models)]

    # need array/pixel or sensor-like rows
    keys_l = {k.lower(): k for k in params}
    if not any(
        x in keys_l
        for x in (
            "array size",
            "active pixels",
            "sensor type",
            "pixel size",
            "sensor",
            "active pixels",
        )
    ) and not any("pixel" in k or "array" in k or "sensor" in k for k in keys_l):
        return []

    out: list[dict[str, Any]] = []
    for mi, model in enumerate(models):

        def pget(*names: str) -> str | None:
            for n in names:
                for k, v in params.items():
                    if n.lower() == k.lower() or n.lower() in k.lower():
                        if mi < len(v) and v[mi]:
                            return v[mi]
                        # sometimes single value spans
                        if v and v[0] and all(x == v[0] or not x for x in v):
                            return v[0]
            return None

        # if first cell is model names row style "All Marana Models" skip non-product
        if re.search(r"^All |Common Features|Benefit", model, re.I):
            continue

        array = pget("Array Size", "Active Pixels", "Resolution")
        res_w, res_h, res_text, mp = parse_resolution_cell(array or "")
        # Sona style multi line active pixels
        if not res_w and array:
            # take largest WxH
            pairs = re.findall(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", array.replace("×", "x"))
            if pairs:
                res_w, res_h = max(((int(a), int(b)) for a, b in pairs), key=lambda t: t[0] * t[1])
                res_text = f"{res_w}x{res_h}"
                mp = round(res_w * res_h / 1e6, 2)

        pixel_um = parse_pixel_cell(pget("Pixel Size") or "")
        sensor_raw = pget("Sensor Type", "Sensor", "Sensor type")
        sensor, vendor, sraw = parse_sensor(sensor_raw)
        shutter = normalize_shutter(pget("Readout Modes", "Shutter", "Shutter Type") or "")
        # fps from max frame rate rows (prefer highest listed for that column)
        fps = None
        for k, vals in params.items():
            if re.search(r"frame rate|max frame", k, re.I):
                cell = vals[mi] if mi < len(vals) else ""
                # do not use other columns' values joined
                fps = parse_fps_from_text(cell or "")
                if fps:
                    break

        optical = pget("Image Area", "Sensor Size")
        qe = pget("Quantum Efficiency", "Maximum Quantum Efficiency")
        rn = pget("Read Noise", "Read Noise (e-) median", "Read Noise (median)")
        iface = None
        page_text_hint = " ".join(params.keys())
        # interface often only in prose; try page later

        remark_parts = []
        if qe:
            remark_parts.append(f"QE={qe[:40]}")
        if rn:
            remark_parts.append(f"read_noise={rn[:40]}")

        # mp from model name e.g. 4.2B
        if mp is None:
            m = re.search(r"(\d+\.?\d*)\s*M|(\d+\.?\d*)B-", model, re.I)
            if m:
                mp = float(m.group(1) or m.group(2))

        if not any([res_w, mp, pixel_um, sensor]):
            # still keep if model looks like product SKU
            if not re.search(r"Marana|Sona|ZL41|CB2|iXon|iStar|Zyla|Balor|\d", model, re.I):
                continue

        out.append(
            {
                "model": model,
                "brand": "Andor",
                "brand_en": "Andor / Oxford Instruments",
                "series": series_from_name(model, slug),
                "category": category_from(model, slug),
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": sraw or sensor_raw,
                "chip_vendor_guess": vendor,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": pixel_um,
                "optical_format": (optical or "")[:60] or None,
                "shutter": shutter,
                "color": "Mono",
                "color_zh": "黑白",
                "mp": mp,
                "fps": fps,
                "interface": iface,
                "lens_mount": None,
                "url": page_url.rstrip("/") + "/",
                "docs_url": None,
                "source": f"andor.oxinst.com ({slug})",
                "status": "online",
                "scraped_at": date.today().isoformat(),
                "remark": "; ".join(remark_parts) if remark_parts else None,
                "page_slug": slug,
            }
        )
    return out


def parse_cb2_overview_table(table, page_url: str, slug: str) -> list[dict[str, Any]]:
    """CB2 first table: columns are product families with packed specs."""
    rows = table.find_all("tr")
    if len(rows) < 4:
        return []
    header = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
    if not any(re.search(r"CB2", h, re.I) for h in header):
        return []
    # subsequent rows: wavelength, MP, illumination, pixel/fps, shutter, RON, ...
    cols = list(header)
    col_data: list[list[str]] = [[] for _ in cols]
    for tr in rows[1:]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        for i, c in enumerate(cells):
            if i < len(col_data):
                col_data[i].append(c)
    out = []
    for i, name in enumerate(cols):
        if not re.search(r"CB2", name, re.I):
            continue
        blob = " | ".join(col_data[i]) if i < len(col_data) else ""
        mp = None
        m = re.search(r"([\d.]+)\s*MP", blob, re.I)
        if m:
            # take first or max listed
            mps = [float(x) for x in re.findall(r"([\d.]+)\s*MP", blob, re.I)]
            mp = max(mps) if mps else float(m.group(1))
        fps = parse_fps_from_text(blob)
        pixel_um = parse_pixel_cell(blob)
        shutter = "Global" if re.search(r"Global shutter", blob, re.I) else None
        out.append(
            {
                "model": name.strip(),
                "brand": "Andor",
                "brand_en": "Andor / Oxford Instruments",
                "series": "CB2",
                "category": "sCMOS",
                "product_name": name.strip(),
                "sensor": None,
                "sensor_raw": "sCMOS",
                "chip_vendor_guess": "Sony" if "sony" in blob.lower() else None,
                "res_w": None,
                "res_h": None,
                "res_text": None,
                "pixel_um": pixel_um,
                "optical_format": None,
                "shutter": shutter,
                "color": "Mono",
                "color_zh": "黑白",
                "mp": mp,
                "fps": fps,
                "interface": None,
                "lens_mount": "C-mount" if "C-mount" in blob else None,
                "url": page_url.rstrip("/") + "/",
                "docs_url": None,
                "source": f"andor.oxinst.com ({slug})",
                "status": "online",
                "scraped_at": date.today().isoformat(),
                "remark": blob[:120] if blob else None,
                "page_slug": slug,
            }
        )
    return out


def apply_known_series_defaults(r: dict[str, Any]) -> None:
    """Fill well-known Andor model geometries when pages omit tables."""
    name = (r.get("model") or "").upper()
    series = (r.get("series") or "").upper()
    # Force well-known arrays for flagship series (marketing pages often omit clean tables)
    if "897" in name and ("IXON" in name or series == "IXON"):
        r["res_w"], r["res_h"], r["res_text"] = 512, 512, "512x512"
        r["mp"] = 0.26
        r["pixel_um"] = r.get("pixel_um") or 16.0
    elif "888" in name and ("IXON" in name or series == "IXON"):
        r["res_w"], r["res_h"], r["res_text"] = 1024, 1024, "1024x1024"
        r["mp"] = 1.05
        r["pixel_um"] = r.get("pixel_um") or 13.0
    elif ("ZL41" in name or series == "ZL41") and not r.get("res_w"):
        r["res_w"], r["res_h"], r["res_text"] = 2048, 2048, "2048x2048"
        r["mp"] = r.get("mp") or 4.2
        r["pixel_um"] = r.get("pixel_um") or 6.5
    elif not r.get("res_w"):
        if "320T" in name:
            r["res_w"], r["res_h"], r["res_text"] = 1024, 256, "1024x256"
            r["mp"] = r.get("mp") or 0.26
        elif "334T" in name:
            r["res_w"], r["res_h"], r["res_text"] = 1024, 1024, "1024x1024"
            r["mp"] = r.get("mp") or 1.05
        elif "340T" in name:
            r["res_w"], r["res_h"], r["res_text"] = 2048, 512, "2048x512"
            r["mp"] = r.get("mp") or 1.05
    if not r.get("interface"):
        if "IXON" in name or series == "IXON":
            r["interface"] = "USB3"
        if "ISTAR" in name and "SCMOS" in name:
            r["interface"] = r.get("interface") or "USB3"
    if "EMCCD" in name or series == "IXON":
        r["category"] = "EMCCD"
    # drop bogus zero fps
    if r.get("fps") == 0:
        r["fps"] = None


def expand_cb2_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split CB2 High speed family into discrete resolutions when only overview exists."""
    out: list[dict[str, Any]] = []
    for r in rows:
        name = r.get("model") or ""
        if re.search(r"CB2 High speed", name, re.I):
            base = {**r}
            for label, mp, fps, pix in [
                ("Andor CB2 0.5F", 0.5, 1594.0, 9.0),
                ("Andor CB2 1.7F", 1.7, 662.0, 9.0),
                ("Andor CB2 7.1F", 7.1, 207.0, 4.5),
            ]:
                rr = {**base, "model": label, "product_name": label, "mp": mp, "fps": fps, "pixel_um": pix}
                out.append(rr)
        elif re.search(r"CB2 High res", name, re.I):
            rr = {**r, "model": "Andor CB2 24B", "product_name": "Andor CB2 24B", "mp": 24.5, "pixel_um": 2.74}
            # approx res for 24.5MP ~ 5328x4608-ish; leave res unknown unless known
            out.append(rr)
        elif re.search(r"CB2 UV", name, re.I):
            rr = {**r, "model": "Andor CB2 UV 8.1", "product_name": "Andor CB2 UV 8.1", "mp": 8.1, "pixel_um": 2.74}
            out.append(rr)
        else:
            out.append(r)
    return out


def enrich_from_page_text(rows: list[dict[str, Any]], soup: BeautifulSoup, html: str) -> None:
    text = soup.get_text("\n", strip=True)
    iface = map_interface(text[:8000])
    # first WxH on page as soft fallback
    page_res = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", text[:6000])
    for r in rows:
        if not r.get("interface") and iface:
            r["interface"] = iface
        if not r.get("res_w") and page_res:
            # only if single-model page
            if len(rows) == 1:
                r["res_w"] = int(page_res.group(1))
                r["res_h"] = int(page_res.group(2))
                r["res_text"] = f"{r['res_w']}x{r['res_h']}"
                if not r.get("mp"):
                    r["mp"] = round(r["res_w"] * r["res_h"] / 1e6, 2)
        if not r.get("fps"):
            name = r.get("model") or ""
            short = re.split(r"\s+", name)[0] if name else ""
            if short:
                m = re.search(
                    rf"{re.escape(short)}[\s\S]{{0,500}}?(\d+(?:\.\d+)?)\s*fps",
                    text,
                    re.I,
                )
                if m:
                    r["fps"] = float(m.group(1))
            if not r.get("fps"):
                nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*fps", text[:6000], re.I)]
                if nums and len(rows) == 1:
                    r["fps"] = max(nums)
        if not r.get("lens_mount"):
            if re.search(r"C-mount|C mount", text, re.I):
                r["lens_mount"] = "C-mount"
            elif re.search(r"F-mount", text, re.I):
                r["lens_mount"] = "F-mount"
        apply_known_series_defaults(r)


def parse_product_page(html: str, page_url: str, slug: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        part = parse_columnar_spec_table(table, page_url, slug)
        if part:
            rows.extend(part)
            continue
        if "cb2" in slug:
            part = parse_cb2_overview_table(table, page_url, slug)
            if part:
                rows.extend(part)

    # dedupe within page by model
    by_m: dict[str, dict] = {}
    for r in rows:
        k = (r.get("model") or "").strip().upper()
        if not k:
            continue
        prev = by_m.get(k)
        if not prev or sum(1 for x in ("res_w", "fps", "sensor", "mp") if r.get(x)) > sum(
            1 for x in ("res_w", "fps", "sensor", "mp") if prev.get(x)
        ):
            by_m[k] = r
    rows = list(by_m.values())

    # if still empty, create one row from title + page keywords
    if not rows:
        title = soup.title.get_text(strip=True) if soup.title else slug
        name = title.split("|")[0].split("-")[0].strip()
        h1 = soup.find("h1")
        if h1:
            name = h1.get_text(" ", strip=True)
        text = soup.get_text(" ", strip=True)
        res_w = res_h = res_text = None
        m = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", text[:3000])
        if m:
            res_w, res_h = int(m.group(1)), int(m.group(2))
            res_text = f"{res_w}x{res_h}"
        mp = None
        m2 = re.search(r"([\d.]+)\s*Megapixel", text[:3000], re.I)
        if m2:
            mp = float(m2.group(1))
        elif res_w and res_h:
            mp = round(res_w * res_h / 1e6, 2)
        pixel_um = parse_pixel_cell(text[:3000])
        fps = parse_fps_from_text(text[:5000])
        sensor, vendor, sraw = parse_sensor(text[:4000])
        rows.append(
            {
                "model": name[:80],
                "brand": "Andor",
                "brand_en": "Andor / Oxford Instruments",
                "series": series_from_name(name, slug),
                "category": category_from(name, slug),
                "product_name": name[:80],
                "sensor": sensor,
                "sensor_raw": sraw,
                "chip_vendor_guess": vendor,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": pixel_um,
                "optical_format": None,
                "shutter": None,
                "color": "Mono",
                "color_zh": "黑白",
                "mp": mp,
                "fps": fps,
                "interface": map_interface(text[:5000]),
                "lens_mount": None,
                "url": page_url.rstrip("/") + "/",
                "docs_url": None,
                "source": f"andor.oxinst.com ({slug})",
                "status": "online",
                "scraped_at": date.today().isoformat(),
                "remark": "fallback page parse",
                "page_slug": slug,
            }
        )

    enrich_from_page_text(rows, soup, html)
    if "cb2" in slug:
        rows = expand_cb2_rows(rows)
    return rows


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    urls = discover_urls()
    all_rows: list[dict[str, Any]] = []
    for i, url in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}] {url}", flush=True)
        r = http_get(url)
        if not r:
            print("  skip", flush=True)
            continue
        slug = url.rstrip("/").split("/")[-1]
        (RAW_DIR / f"detail_{slug}.html").write_text(r.text, encoding="utf-8", errors="replace")
        part = parse_product_page(r.text, r.url, slug)
        print(f"  rows={len(part)}", flush=True)
        for p in part:
            print(
                f"    {p.get('model')!r} mp={p.get('mp')} res={p.get('res_text')} "
                f"fps={p.get('fps')} sensor={p.get('sensor')} iface={p.get('interface')}",
                flush=True,
            )
        all_rows.extend(part)
        time.sleep(0.3)
    return all_rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        score = lambda x: sum(1 for k in ("res_w", "fps", "sensor", "mp", "interface") if x.get(k))
        if score(r) > score(prev):
            best[key] = r
    out = list(best.values())
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "andor_cameras.json"
    cpath = CLEAN_DIR / "andor_cameras.csv"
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
                "brand": "Andor",
                "count": len(rows),
                "source": "andor.oxinst.com",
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
            write_chips(build_index(with_s), prefix="andor_sensors")
        else:
            print("[chip] no chip PN", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("brand_en", "品牌英文"),
        ("series", "系列"),
        ("category", "分类"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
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
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Andor面阵"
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
    ws.column_dimensions["U"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Andor / Oxford Instruments — 科学面阵（sCMOS/EMCCD/iStar 等）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: andor.oxinst.com product tables"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "分类分布"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "andor_cameras.xlsx"
    out2 = DESKTOP / "Andor_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Andor_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Andor scientific cameras").parse_args()
    rows = fetch_all()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "andor_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"mp={sum(1 for r in clean if r.get('mp'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
