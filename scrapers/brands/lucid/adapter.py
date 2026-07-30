"""
LUCID Vision Labs industrial area-scan adapter.

Sources:
  - https://thinklucid.com/wp-json/wp/v2/product (product list)
  - Product detail pages: Model SKUs table + Sensor Properties

Series: Atlas / Atlas10 / Atlas25 / Phoenix / Triton / Triton2 / Triton10
Skips accessories and Helios ToF (not 2D area-scan).

Usage:
  python -m scrapers.brands.lucid.adapter
  python -m scrapers.brands.lucid.adapter --max-pages 20 --delay 0.15
  python -m scrapers.brands.lucid.adapter --from-cache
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
from bs4 import BeautifulSoup, Tag
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://thinklucid.com"
WP_PRODUCTS = f"{BASE}/wp-json/wp/v2/product"
RAW_DIR = _ROOT / "storage" / "raw" / "lucid"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/html, */*",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

# Accessories / non-camera product title/slug noise
ACC_RE = re.compile(
    r"cable|tripod|mount-lens|lens-tube|lens tube|heatsink|heat-sink|"
    r"\bnic\b|network.?card|poe.?injector|power.?supply|adapter|"
    r"bracket|screw|kit|filter|led|light|sfp|transceiver|hub|"
    r"enclosure|tube|edmund|optics.?c-mount|lens.?|ip67.?tfl|"
    r"gpio.?cap|accessory|breakout|trigger.?board",
    re.I,
)

# Product must look like a camera family page
CAM_RE = re.compile(
    r"\b(atlas10|atlas25|atlas|phoenix|triton2|triton10|triton)\b",
    re.I,
)

# Helios = ToF depth, not 2D area-scan for phase 1
HELIOS_RE = re.compile(r"helios|time.?of.?flight|\btof\b", re.I)

# Orderable SKU tokens on LUCID site
# ATL=Atlas 5GigE, ATP=Atlas IP67/SWIR, ATV=Atlas25, ASX=Atlas10 SWIR
# PHX/PHXET=Phoenix, TRI=Triton, TRT=Triton2, TRX=Triton10
SKU_RE = re.compile(
    r"\b((?:PHXET|PHX|PDH|ATL|ATP|ATV|ASX|ATX|TRX|TRT|TDR|TRS|TRI)[A-Z0-9][A-Z0-9\-]{2,28})\b",
    re.I,
)

LINE_SCAN_RE = re.compile(r"linescan|line.?scan|dragster", re.I)


def http_get(url: str, tries: int = 4, timeout: int = 55) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            if r.status_code == 404:
                return None
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.5 + i * 0.4)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def series_from_blob(slug: str, title: str, model: str | None = None) -> str:
    blob = f"{slug} {title} {model or ''}".lower()
    mu = (model or "").upper()
    # Prefer SKU prefix when present
    if mu.startswith("ATV"):
        return "Atlas25"
    if mu.startswith("TRX"):
        return "Triton10"
    if mu.startswith("TRT"):
        return "Triton2"
    if mu.startswith(("TDR", "TRS")):
        return "Triton"  # AltaView HDR / Smart
    if mu.startswith("ASX"):
        return "Atlas10"
    if mu.startswith("ATP"):
        # IP67 Atlas family (5GigE or GigE SWIR)
        return "Atlas"
    if mu.startswith(("PHXET", "PHX", "PDH")):
        return "Phoenix"
    if mu.startswith("ATL"):
        if "atlas10" in blob or "atlas-10" in blob:
            return "Atlas10"
        return "Atlas"
    if mu.startswith("TRI"):
        if "triton10" in blob:
            return "Triton10"
        if "triton2" in blob:
            return "Triton2"
        return "Triton"

    if "atlas25" in blob or "atlas-25" in blob:
        return "Atlas25"
    if "atlas10" in blob or "atlas-10" in blob:
        return "Atlas10"
    if "triton10" in blob or "triton-10" in blob:
        return "Triton10"
    if "triton2" in blob or "triton-2" in blob:
        return "Triton2"
    if "phoenix" in blob:
        return "Phoenix"
    if "triton" in blob:
        return "Triton"
    if "atlas" in blob:
        return "Atlas"
    return "LUCID"


def map_interface(
    connector: str | None = None,
    series: str | None = None,
    page_text: str | None = None,
) -> str | None:
    blob = f"{connector or ''} {page_text or ''}".lower()
    blob_ns = blob.replace(" ", "")
    # Order matters: 25 / 10 / 2.5 before bare 5 (avoid 2.5gbase matching 5gbase)
    if re.search(r"(?<![0-9.])25\s*g|25gbase", blob, re.I) or series == "Atlas25":
        return "25GigE"
    if re.search(r"(?<![0-9.])10\s*g|10gbase", blob, re.I) or series in {"Atlas10", "Triton10"}:
        return "10GigE"
    if re.search(r"2\.5\s*g|2\.5gbase", blob, re.I) or series == "Triton2":
        return "2.5GigE"
    if re.search(r"(?<![0-9.])5\s*gbase|(?<![0-9.])5gige|(?<![0-9.])5\s*gige", blob, re.I):
        return "5GigE"
    if "usb3" in blob_ns or "usb 3" in blob or "usb3.0" in blob_ns or "usb3.1" in blob_ns:
        return "USB3"
    if "usb2" in blob_ns:
        return "USB2"
    if "cxp" in blob_ns or "coax" in blob:
        return "CXP"
    if "gige" in blob_ns or "gigabit" in blob or re.search(r"(?<![0-9.])gbase-?t", blob_ns):
        return "GigE"
    # series defaults (no explicit connector speed)
    if series == "Atlas":
        return "5GigE"
    if series == "Atlas10":
        return "10GigE"
    if series == "Atlas25":
        return "25GigE"
    if series == "Triton2":
        return "2.5GigE"
    if series == "Triton10":
        return "10GigE"
    if series in {"Triton", "Phoenix"}:
        return "GigE"
    return None


def map_color(chroma: str | None, model: str | None = None, title: str | None = None) -> tuple[str | None, str | None]:
    blob = f"{chroma or ''} {model or ''} {title or ''}".lower()
    if "polar" in blob:
        return "Polarization", "偏振"
    if "swir" in blob or "ingaas" in blob:
        return "SWIR", "SWIR"
    if "uv" in blob:
        return "UV", "UV"
    if "nir" in blob and "color" not in blob:
        return "NIR", "NIR"
    if "mono" in blob or "b/w" in blob or "monochrome" in blob:
        return "Mono", "黑白"
    if "color" in blob or "bayer" in blob:
        return "Color", "彩色"
    # SKU suffix heuristics: -MC/-MT mono, -CC/-CT color, -PC/-QC polar, -WC SWIR
    mu = (model or "").upper()
    m = re.search(r"-([A-Z]{1,5})(?:-|$)", mu)
    if m:
        suf = m.group(1)
        if suf in {"WC"}:
            return "SWIR", "SWIR"
        if suf.startswith("Q") or suf.startswith("P"):
            return "Polarization", "偏振"
        if suf.startswith("M") or suf in {"EC"}:  # EC = event mono
            return "Mono", "黑白"
        if suf.startswith("C"):
            return "Color", "彩色"
    return None, None


def clean_sensor(raw: str | None) -> tuple[str | None, str | None, str | None]:
    """Return (sensor_code, sensor_raw, vendor)."""
    if not raw:
        return None, None, None
    text = re.sub(r"\s+", " ", raw).strip()
    # Prefer first IMX / CMV / GMAX / PYTHON / EV76 etc.
    m = re.search(
        r"((?:Sony\s+)?IMX\d+[A-Z]*|"
        r"(?:OnSemi|onsemi|ON\s*Semi)\s+XGS\s*\d+|"
        r"XGS\s*\d+|"
        r"GMAX\d+[A-Z0-9]*|CMV\d+[A-Z0-9]*|PYTHON\d+|EV76\d+[A-Z0-9]*|"
        r"AR\d+[A-Z0-9]*|GSENSE\d+[A-Z0-9]*|GL\d+[A-Z0-9]*)",
        text,
        re.I,
    )
    code = None
    if m:
        code = re.sub(r"^(?:Sony|OnSemi|onsemi|ON\s*Semi)\s+", "", m.group(1), flags=re.I).strip()
        code = re.sub(r"\s+", "", code)
    vendor = guess_sensor_vendor(code or text)
    if vendor in (None, "Unknown") and re.search(r"xgs|onsemi|on\s*semi", text, re.I):
        vendor = "onsemi"
    return code, text, vendor


def parse_optical(size_text: str | None) -> str | None:
    if not size_text:
        return None
    # e.g. 11.1mm (Type 2/3″)  or  Type 1"
    m = re.search(r"Type\s*([0-9./]+)\s*[\"″']?", size_text, re.I)
    if m:
        return fix_optical_format(m.group(1))
    m2 = re.search(r"([0-9.]+)\s*mm", size_text, re.I)
    if m2:
        return f"{m2.group(1)}mm"
    return fix_optical_format(size_text.strip()) if size_text.strip() else None


def is_camera_product(slug: str, title: str) -> bool:
    blob = f"{slug} {title}"
    if HELIOS_RE.search(blob):
        return False
    if LINE_SCAN_RE.search(blob):
        return False
    if ACC_RE.search(blob):
        return False
    if not CAM_RE.search(blob):
        return False
    # product pages are usually "… MP Model (IMX…)" or series sensor pages
    if re.search(r"\bmp\b|imx|model|polarized|swir|uv\b|gmax|xgs|evs", blob, re.I):
        return True
    # short series listing pages without sensor may still be cameras
    if re.search(r"^(atlas|phoenix|triton)", slug, re.I) and "camera" not in title.lower():
        # skip pure marketing landings without product path handled elsewhere
        if "/product/" in slug:
            return True
        return bool(re.search(r"mp|imx|model", blob, re.I))
    return True


def fetch_wp_products(max_pages: int | None = None) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache = RAW_DIR / "wp_products_all.json"
    all_prods: list[dict[str, Any]] = []
    pages = max_pages or 30
    for page in range(1, pages + 1):
        try:
            r = SESSION.get(
                WP_PRODUCTS,
                params={"per_page": 100, "page": page, "status": "publish"},
                timeout=60,
            )
        except Exception as e:
            print(f"[wp] page {page} error {e}", flush=True)
            break
        print(f"[wp] page {page} status={r.status_code} bytes={len(r.content)}", flush=True)
        if r.status_code != 200:
            break
        data = r.json()
        if not data:
            break
        all_prods.extend(data)
        if len(data) < 100:
            break
        time.sleep(0.15)
    cache.write_text(json.dumps(all_prods, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[wp] total products {len(all_prods)}", flush=True)
    return all_prods


def load_wp_products(from_cache: bool) -> list[dict[str, Any]]:
    cache = RAW_DIR / "wp_products_all.json"
    if from_cache and cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        print(f"[wp] cache {len(data)} products", flush=True)
        return data
    return fetch_wp_products()


def table_as_rows(table: Tag) -> list[list[str]]:
    rows: list[list[str]] = []
    for tr in table.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if any(cells):
            rows.append(cells)
    return rows


def parse_kv_tables(soup: BeautifulSoup) -> dict[str, str]:
    """Parse 2-col property tables (Sensor Properties / Physical Properties)."""
    kv: dict[str, str] = {}
    for table in soup.find_all("table"):
        rows = table_as_rows(table)
        if not rows:
            continue
        # section header alone
        for row in rows:
            if len(row) >= 2 and row[0] and row[1] and row[0].lower() not in {
                "model skus",
                "sensor",
                "resolution",
                "frame rate",
                "sensor properties",
                "physical properties",
                "camera features",
                "emva 1288",
            }:
                key = row[0].strip().rstrip("*")
                val = row[1].strip()
                if key and val and len(key) < 80:
                    kl = key.lower()
                    if kl not in kv or len(val) > len(kv[kl]):
                        kv[kl] = val
    return kv


def parse_summary_cards(soup: BeautifulSoup) -> dict[str, str]:
    """Top mini tables: Sensor / Resolution / Frame Rate."""
    out: dict[str, str] = {}
    for table in soup.find_all("table"):
        rows = table_as_rows(table)
        if len(rows) == 2 and len(rows[0]) == 1 and len(rows[1]) == 1:
            k = rows[0][0].strip().lower()
            v = rows[1][0].strip()
            if k in {"sensor", "resolution", "frame rate"} and v:
                out[k] = v
    return out


def parse_sku_tables(soup: BeautifulSoup) -> list[dict[str, str]]:
    """All Model SKUs tables → list of row dicts."""
    items: list[dict[str, str]] = []
    for table in soup.find_all("table"):
        rows = table_as_rows(table)
        if not rows:
            continue
        header = [h.strip() for h in rows[0]]
        header_l = [h.lower() for h in header]
        if not header_l or "model skus" not in header_l[0]:
            # sometimes first cell is exactly Model SKUs
            if not any("model sku" in h for h in header_l):
                continue
        # normalize header keys
        keys = []
        for h in header:
            hl = h.lower().strip()
            if "model sku" in hl:
                keys.append("sku")
            elif "chroma" in hl:
                keys.append("chroma")
            elif "lens" in hl:
                keys.append("lens_mount")
            elif "connector" in hl or "gige" in hl or "usb" in hl or "base-t" in hl:
                keys.append("connector")
            elif "sensitivity" in hl:
                keys.append("sensitivity")
            elif "cooling" in hl:
                keys.append("cooling")
            elif "accessory" in hl:
                keys.append("accessory")
            else:
                keys.append(re.sub(r"\W+", "_", hl)[:40] or "col")
        for row in rows[1:]:
            if not row:
                continue
            # pad
            while len(row) < len(keys):
                row.append("")
            d = {keys[i]: row[i].strip() for i in range(len(keys))}
            sku = d.get("sku") or ""
            m = SKU_RE.search(sku)
            if not m:
                continue
            d["sku"] = m.group(1).upper()
            items.append(d)
    return items


def slug_cache_name(slug: str) -> str:
    safe = re.sub(r"[^\w\-]+", "-", slug)[:80]
    return f"product_{safe}.html"


def fetch_detail(url: str, slug: str, from_cache: bool, delay: float) -> str | None:
    path = RAW_DIR / "pages" / slug_cache_name(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    if from_cache and path.exists() and path.stat().st_size > 2000:
        return path.read_text(encoding="utf-8", errors="replace")
    r = http_get(url)
    if not r:
        return None
    path.write_text(r.text, encoding="utf-8", errors="replace")
    if delay:
        time.sleep(delay)
    return r.text


def build_rows_from_page(
    html: str,
    *,
    url: str,
    slug: str,
    title: str,
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    summary = parse_summary_cards(soup)
    kv = parse_kv_tables(soup)
    skus = parse_sku_tables(soup)

    sensor_raw = (
        kv.get("sensor model")
        or summary.get("sensor")
        or ""
    )
    sensor, sensor_raw_clean, vendor = clean_sensor(sensor_raw)

    res_blob = kv.get("resolution") or summary.get("resolution") or ""
    res_w = res_h = res_text = None
    if res_blob:
        # prefer "2448 x 2048"
        res_w, res_h, res_text = parse_resolution_hv(
            res_blob.replace("×", "x").replace("*", "x").replace(",", "")
        )
    mp = parse_mp(res_blob) or parse_mp(summary.get("resolution") or "")
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    # Prefer top summary card (clean "98 FPS"); sensor-table text can start with res numbers
    fps = parse_fps(summary.get("frame rate"))
    if fps is None:
        fps = parse_fps(kv.get("framerate") or kv.get("framerate*"))
    # Sanity: area-scan FPS rarely equals horizontal resolution
    if fps is not None and res_w and abs(fps - res_w) < 0.5:
        fps = parse_fps(summary.get("frame rate"))
    if fps is not None and fps > 5000:
        fps = None
    pixel = parse_pixel_um(kv.get("pixel size") or "")
    shutter = normalize_shutter(kv.get("shutter type") or "")
    optical = parse_optical(kv.get("sensor size") or "")

    series_guess = series_from_blob(slug, title)
    page_iface_hint = " ".join(
        [
            summary.get("frame rate") or "",
            title,
            slug,
            " ".join(soup.stripped_strings)[:500] if False else "",
        ]
    )
    # connector headers from first sku table
    default_connector = None
    for t in soup.find_all("table"):
        rows = table_as_rows(t)
        if rows and any("model sku" in (rows[0][0] or "").lower() for _ in [0] if rows[0]):
            for h in rows[0]:
                if re.search(r"connector|gbase|gige|usb", h, re.I):
                    default_connector = h
                    break
            break

    remarks_bits = []
    if "swir" in (slug + title).lower() or "ingaas" in (sensor_raw or "").lower():
        remarks_bits.append("SWIR")
    if "polar" in (slug + title).lower():
        remarks_bits.append("Polarization")
    if "uv" in (slug + title).lower():
        remarks_bits.append("UV")

    out: list[dict[str, Any]] = []
    today = date.today().isoformat()

    if not skus:
        # fallback single row without discrete SKU
        model = None
        # try title or any SKU in page
        text_sample = soup.get_text(" ", strip=True)[:8000]
        found = SKU_RE.findall(text_sample)
        if found:
            # take unique base models
            for f in found[:1]:
                model = f
        if not model:
            model = re.sub(r"<[^>]+>", "", title)
            model = re.sub(r"\s+", " ", model).strip()[:80]
        color, color_zh = map_color(None, model, title)
        series = series_from_blob(slug, title, model)
        iface = map_interface(default_connector, series, page_iface_hint)
        out.append(
            {
                "model": model,
                "brand": "LUCID",
                "series": series,
                "category": series,
                "product_name": re.sub(r"<[^>]+>", "", title).strip(),
                "sensor": sensor,
                "sensor_raw": sensor_raw_clean or sensor_raw or None,
                "chip_vendor_guess": vendor,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text or (f"{res_w}x{res_h}" if res_w and res_h else None),
                "pixel_um": pixel,
                "optical_format": optical,
                "shutter": shutter,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": iface,
                "lens_mount": kv.get("lens mount"),
                "url": url,
                "status": "online_detail",
                "source": "thinklucid.com",
                "scraped_at": today,
                "remark": "; ".join(remarks_bits) if remarks_bits else None,
            }
        )
        return out

    for sk in skus:
        model = (sk.get("sku") or "").strip()
        # normalize casing
        model = model.upper() if re.match(r"^[A-Za-z0-9\-]+$", model) else model
        chroma = sk.get("chroma")
        mount = sk.get("lens_mount") or kv.get("lens mount")
        connector = sk.get("connector") or default_connector
        color, color_zh = map_color(chroma, model, title)
        # Slug wins for series (same sensor SKU families are series-specific)
        sl = slug.lower()
        if "atlas25" in sl:
            series = "Atlas25"
        elif "atlas10" in sl:
            series = "Atlas10"
        elif "triton10" in sl:
            series = "Triton10"
        elif "triton2" in sl:
            series = "Triton2"
        elif "phoenix" in sl:
            series = "Phoenix"
        elif "atlas" in sl:
            series = "Atlas"
        elif "triton" in sl:
            series = "Triton"
        else:
            series = series_from_blob(slug, title, model)

        # Connector cell is often just "M12"/"RJ45"; keep table header for speed/iface
        iface = map_interface(
            f"{connector or ''} {default_connector or ''}",
            series,
            f"{slug} {title}",
        )
        rem = list(remarks_bits)
        if sk.get("cooling"):
            rem.append(f"cooling={sk['cooling']}")
        if sk.get("sensitivity"):
            rem.append(sk["sensitivity"])
        if connector and connector not in {"M12", "RJ45"}:
            # keep non-trivial connector note
            if iface and connector.lower() not in (iface or "").lower():
                rem.append(f"conn={connector}")

        # per-SKU sensor override for polar pages listing two sensors in summary
        sens = sensor
        sraw = sensor_raw_clean or sensor_raw
        if chroma and "polar" in chroma.lower():
            if "mono" in chroma.lower() and "IMX250MZR" in (sensor_raw or ""):
                sens, sraw, vendor = clean_sensor("Sony IMX250MZR CMOS")
            elif "color" in chroma.lower() and "IMX250MYR" in (sensor_raw or ""):
                sens, sraw, vendor = clean_sensor("Sony IMX250MYR CMOS")

        out.append(
            {
                "model": model,
                "brand": "LUCID",
                "series": series,
                "category": series,
                "product_name": re.sub(r"<[^>]+>", "", title).strip(),
                "sensor": sens,
                "sensor_raw": sraw or None,
                "chip_vendor_guess": vendor or guess_sensor_vendor(sens or sraw or ""),
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text or (f"{res_w}x{res_h}" if res_w and res_h else None),
                "pixel_um": pixel,
                "optical_format": optical,
                "shutter": shutter,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": iface,
                "lens_mount": mount,
                "url": url,
                "status": "online_detail",
                "source": "thinklucid.com",
                "scraped_at": today,
                "remark": "; ".join(rem) if rem else None,
            }
        )
    return out


def fetch_all(from_cache: bool = False, max_pages: int | None = None, delay: float = 0.18) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    products = load_wp_products(from_cache=from_cache)
    cameras = []
    for p in products:
        slug = p.get("slug") or ""
        title = (p.get("title") or {}).get("rendered") or ""
        link = p.get("link") or urljoin(BASE, f"/product/{slug}/")
        if not is_camera_product(slug, title):
            continue
        cameras.append((slug, title, link))
    print(f"[filter] camera product pages: {len(cameras)}", flush=True)

    rows: list[dict[str, Any]] = []
    for i, (slug, title, link) in enumerate(cameras, 1):
        if max_pages is not None and i > max_pages:
            print(f"[stop] max-pages={max_pages}", flush=True)
            break
        print(f"[{i}/{len(cameras)}] {slug}", flush=True)
        html = fetch_detail(link, slug, from_cache=from_cache, delay=delay)
        if not html:
            print(f"  skip (no html)", flush=True)
            continue
        part = build_rows_from_page(html, url=link, slug=slug, title=title)
        print(f"  skus={len(part)}", flush=True)
        rows.extend(part)
    return rows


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
                for f in ("res_w", "sensor", "fps", "interface", "optical_format", "color", "shutter")
                if x.get(f) not in (None, "")
            )

        if score(r) > score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "lucid_cameras.json"
    cpath = CLEAN_DIR / "lucid_cameras.csv"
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
                "brand": "LUCID",
                "count": len(rows),
                "source": "thinklucid.com wp-json + product detail",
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
            write_chips(build_index(with_s), prefix="lucid_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "分辨率宽"),
        ("res_h", "分辨率高"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("mp", "像素数_MP"),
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
    ws.title = "LUCID面阵"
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["E"].width = 36
    ws.column_dimensions["U"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "LUCID Vision Labs — 工业面阵相机（thinklucid.com，已排除 Helios ToF / 配件）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://thinklucid.com/ (WP product + detail SKU tables)"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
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

    out1 = CLEAN_DIR / "lucid_cameras.xlsx"
    out2 = DESKTOP / "LUCID_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "LUCID_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="LUCID area-scan adapter")
    ap.add_argument("--from-cache", action="store_true", help="reuse raw WP JSON + HTML pages")
    ap.add_argument("--max-pages", type=int, default=None, help="limit camera product pages")
    ap.add_argument("--delay", type=float, default=0.18)
    args = ap.parse_args()

    rows = fetch_all(from_cache=args.from_cache, max_pages=args.max_pages, delay=args.delay)
    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} "
        f"res={sum(1 for r in rows if r.get('res_w'))} "
        f"sensor={sum(1 for r in rows if r.get('sensor'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))} "
        f"fps={sum(1 for r in rows if r.get('fps') is not None)} "
        f"color={sum(1 for r in rows if r.get('color'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
