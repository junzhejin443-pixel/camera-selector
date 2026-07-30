"""
The Imaging Source (TIS) industrial area-scan adapter.

Sources:
  - https://www.theimagingsource.com/en-us/product/industrial/
  - https://www.theimagingsource.com/en-us/product/board/
  - https://www.theimagingsource.com/en-us/product/unique/
  Series product tables: Product Code, MP, Resolution, FPS, Format, Sensor, …

Usage:
  python -m scrapers.brands.imagingsource.adapter
  python -m scrapers.brands.imagingsource.adapter --from-cache
  python -m scrapers.brands.imagingsource.adapter --max-series 5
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

BASE = "https://www.theimagingsource.com"
LOCALE = "en-us"
RAW_DIR = _ROOT / "storage" / "raw" / "imagingsource"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
)

LANDINGS = [
    f"{BASE}/{LOCALE}/product/industrial/",
    f"{BASE}/{LOCALE}/product/board/",
    f"{BASE}/{LOCALE}/product/unique/",
]

# Product codes: DMK 33GX287, DFM 27UR0135-ML, ViM 43GX900, ViC 47GX568-I67, DFK AFU420-CCS
MODEL_RE = re.compile(
    r"\b("
    r"(?:DMK|DFK|DMM|DFM|DZK|DYK|BGK|BGE|ViM|ViC|VIM|VIC)"
    r"[\s\-]?"
    r"[A-Z0-9][A-Z0-9\-]{2,30}"
    r")\b",
    re.I,
)

# Known extra single-product / non-table series paths
EXTRA_SERIES = [
    f"{BASE}/{LOCALE}/product/industrial/42-mp/",
    f"{BASE}/{LOCALE}/product/industrial/visus/",
    f"{BASE}/{LOCALE}/product/industrial/visus-ip67/",
]


def http_get(url: str, tries: int = 4, timeout: int = 55) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 500:
                return r
            if r.status_code == 404:
                return None
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.5 + i * 0.4)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def normalize_locale(url: str) -> str:
    return re.sub(r"/en-[a-z]{2}/", f"/{LOCALE}/", url, count=1, flags=re.I)


def series_from_model(model: str, series_slug: str | None = None, category: str | None = None) -> str:
    slug = (series_slug or "").lower()
    if slug:
        if "polarsens" in slug:
            return f"{slug.split('-')[0].upper()}-Polarsens" if "-" in slug else "Polarsens"
        if "visus-ip67" in slug or "ip67" in slug:
            return "Visus-IP67"
        if "visus" in slug:
            return "Visus"
        if "42" in slug:
            return "42MP"
        # 33u, 33g, 37u, board 47g …
        label = slug.upper().replace("-", "")
        if category == "board":
            return f"Board-{label}"
        return label
    m = re.sub(r"\s+", "", (model or "").upper())
    # e.g. DMK33GX287 → 33G, DMM27UR → 27U, VIM43G → Visus
    mm = re.search(r"(?:DMK|DFK|DMM|DFM|DZK|DYK)(\d{1,2})([UGBAF])", m)
    if mm:
        return f"{mm.group(1)}{mm.group(2)}"
    if m.startswith(("VIM", "VIC")):
        if "I67" in m:
            return "Visus-IP67"
        return "Visus"
    if "AFU" in m:
        return "42MP"
    return "TIS"


def map_interface(
    model: str | None = None,
    series_slug: str | None = None,
    category: str | None = None,
    page_text: str | None = None,
) -> str | None:
    blob = f"{model or ''} {series_slug or ''} {category or ''} {page_text or ''}".upper()
    blob_ns = blob.replace(" ", "").replace("-", "")
    if "10G" in blob_ns or "10GIGE" in blob_ns:
        return "10GigE"
    if "GIGE" in blob_ns or re.search(r"\bG\d", blob) or re.search(r"\dG\b", series_slug or "", re.I):
        # series slug ending with g: 33g, 38g, 47g
        if re.search(r"g(?:$|[^a-z])", (series_slug or "").lower()) or re.search(
            r"(?:DMK|DFK|DMM|DFM|VIM|VIC)\d+G", blob_ns
        ):
            return "GigE"
    if "USB3" in blob_ns or "USB 3" in blob or re.search(r"\dU", (series_slug or "").upper()):
        return "USB3"
    if "USB2" in blob_ns or "USB 2" in blob:
        return "USB2"
    if "CXP" in blob_ns:
        return "CXP"
    # model letter after series digits: 33GX → GigE, 33UX → USB3
    m = re.sub(r"\s+", "", (model or "").upper())
    if re.search(r"(?:DMK|DFK|DMM|DFM|VIM|VIC)\d+G", m):
        return "GigE"
    if re.search(r"(?:DMK|DFK|DMM|DFM)\d+U", m):
        return "USB3"
    if re.search(r"(?:DMK|DFK|DMM|DFM)\d+B", m):
        # often USB board / USB industrial
        return "USB3"
    if re.search(r"(?:DMK|DFK)\d+A", m) or "AFU" in m:
        return "USB3"
    slug = (series_slug or "").lower()
    if slug.endswith("g") or "gige" in slug:
        return "GigE"
    if slug.endswith("u") or "usb" in slug:
        return "USB3"
    if "visus" in slug:
        return "GigE"
    return None


def map_color(model: str, table_color: str | None = None) -> tuple[str | None, str | None]:
    tc = (table_color or "").lower()
    if "polar" in tc:
        return "Polarization", "偏振"
    if "mono" in tc or "monochrome" in tc or "b/w" in tc:
        return "Mono", "黑白"
    if "color" in tc or "colour" in tc or "bayer" in tc:
        return "Color", "彩色"

    m = re.sub(r"\s+", "", (model or "").upper())
    if "POLAR" in m or re.search(r"33[UG]X\d+P", m):  # rare
        pass
    # Polarsens series models often still DMK/DFK — polar marked via series
    pref = re.match(r"(DMK|DFK|DMM|DFM|DZK|DYK|VIM|VIC|BGK|BGE)", m)
    if pref:
        p = pref.group(1)
        if p in {"DMK", "DMM", "DZK", "VIM", "BGK"}:
            return "Mono", "黑白"
        if p in {"DFK", "DFM", "DYK", "VIC", "BGE"}:
            return "Color", "彩色"
    return None, None


def clean_model(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    s = s.replace("\u200b", "")
    m = MODEL_RE.search(s)
    if m:
        # normalize single spaces between prefix and body
        tok = m.group(1)
        tok = re.sub(r"^(DMK|DFK|DMM|DFM|DZK|DYK|ViM|ViC|VIM|VIC|BGK|BGE)\s*", lambda x: x.group(1).upper() + " ", tok, flags=re.I)
        tok = re.sub(r"\s+", " ", tok).strip()
        # unify ViM casing
        tok = re.sub(r"^VIM\b", "ViM", tok, flags=re.I)
        tok = re.sub(r"^VIC\b", "ViC", tok, flags=re.I)
        return tok
    return s


def clean_sensor(raw: str | None) -> tuple[str | None, str | None, str | None]:
    if not raw:
        return None, None, None
    text = re.sub(r"\s+", " ", raw).strip().replace("\u200b", "")
    m = re.search(
        r"((?:Sony\s+)?IMX\d+[A-Z]*|"
        r"(?:PYTHON|Python)\s*\d+|"
        r"AR\d+[A-Z0-9]*|"
        r"MT9\w+|"
        r"EV\d+[A-Z0-9]*|"
        r"GMAX\d+[A-Z0-9]*|"
        r"XGS\s*\d+|"
        r"CMV\d+)",
        text,
        re.I,
    )
    code = None
    if m:
        code = re.sub(r"^Sony\s+", "", m.group(1), flags=re.I)
        code = re.sub(r"\s+", " ", code).strip()
        code = re.sub(r"^(PYTHON)\s+", r"\1 ", code, flags=re.I)
        # compact PYTHON 1300 → PYTHON1300 optional: keep space or not
        code = re.sub(r"PYTHON\s+", "PYTHON", code, flags=re.I)
    vendor = guess_sensor_vendor(code or text)
    return code, text, vendor


def parse_optical(fmt: str | None) -> str | None:
    if not fmt:
        return None
    s = fmt.replace("\u200b", "").strip()
    # "1 / 2.9 \"" → 1/2.9
    s = re.sub(r"\s+", "", s)
    s = s.replace('"', "").replace("″", "").replace("'", "")
    s = s.replace("／", "/")
    m = re.search(r"(\d+(?:\.\d+)?/\d+(?:\.\d+)?|\d+(?:\.\d+)?)", s)
    if m:
        return fix_optical_format(m.group(1))
    return fix_optical_format(s) if s else None


def discover_series(from_cache: bool = False) -> list[tuple[str, str, str]]:
    """Return list of (url, category, series_slug)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache = RAW_DIR / "series_list.json"
    if from_cache and cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        print(f"[series] cache {len(data)}", flush=True)
        return [(d["url"], d["category"], d["slug"]) for d in data]

    found: dict[str, tuple[str, str]] = {}
    for landing in LANDINGS:
        r = http_get(landing)
        if not r:
            continue
        cat = landing.rstrip("/").split("/")[-1]
        (RAW_DIR / f"landing_{cat}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            full = normalize_locale(urljoin(r.url, a["href"]))
            m = re.search(
                r"/product/(industrial|board|unique)/([^/?#]+)/?$",
                full,
                re.I,
            )
            if not m:
                continue
            category, slug = m.group(1).lower(), m.group(2).lower()
            if slug in {"overview", "index"}:
                continue
            if not full.endswith("/"):
                full += "/"
            found[full] = (category, slug)

    for u in EXTRA_SERIES:
        m = re.search(r"/product/(industrial|board|unique)/([^/?#]+)/", u, re.I)
        if m:
            found[u if u.endswith("/") else u + "/"] = (m.group(1).lower(), m.group(2).lower())

    items = [(u, c, s) for u, (c, s) in sorted(found.items())]
    cache.write_text(
        json.dumps([{"url": u, "category": c, "slug": s} for u, c, s in items], indent=2),
        encoding="utf-8",
    )
    print(f"[series] discovered {len(items)}", flush=True)
    for u, c, s in items:
        print(f"  {c}/{s}", flush=True)
    return items


def table_rows(table: Tag) -> list[tuple[list[str], str | None]]:
    out: list[tuple[list[str], str | None]] = []
    for tr in table.find_all("tr"):
        cells = [c.get_text(" ", strip=True).replace("\u200b", "") for c in tr.find_all(["th", "td"])]
        link = None
        for a in tr.find_all("a", href=True):
            if re.search(r"/product/(industrial|board|unique)/", a["href"], re.I):
                href = a["href"]
                # leaf product has 3 path segments after product
                if re.search(r"/product/(?:industrial|board|unique)/[^/]+/[^/]+", href, re.I):
                    link = normalize_locale(urljoin(BASE, href))
                    break
        if any(cells):
            out.append((cells, link))
    return out


def parse_series_tables(
    html: str,
    *,
    series_url: str,
    category: str,
    series_slug: str,
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    page_text = soup.get_text(" ", strip=True)[:2000]
    today = date.today().isoformat()
    results: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        rows = table_rows(table)
        if len(rows) < 2:
            continue
        header = [h.lower().strip() for h in rows[0][0]]
        if not any("product" in h or "code" in h or "model" in h for h in header):
            # maybe still a camera table if later cells match models
            if not any(MODEL_RE.search(c) for cells, _ in rows[1:3] for c in cells):
                continue

        def col(*names: str) -> int | None:
            for i, h in enumerate(header):
                for n in names:
                    if n in h:
                        return i
            return None

        i_code = col("product code", "product", "model", "camera")
        if i_code is None:
            # first column with a model in body
            for i in range(min(4, len(header))):
                if any(i < len(cells) and MODEL_RE.search(cells[i]) for cells, _ in rows[1:4]):
                    i_code = i
                    break
        if i_code is None:
            continue

        i_mp = col("mp")
        i_res = col("resolution")
        i_fps = col("fps", "frame")
        i_fmt = col("format")
        i_sensor = col("sensor")
        i_mc = col("mono", "color")
        i_shut = col("shutter")
        i_pix = col("pixel")

        for cells, link in rows[1:]:
            # find model
            model_raw = cells[i_code] if i_code < len(cells) else ""
            if not MODEL_RE.search(model_raw.replace(" ", "")):
                model_raw = ""
                for c in cells:
                    if MODEL_RE.search(c):
                        model_raw = c
                        break
            if not model_raw:
                continue
            model = clean_model(model_raw)

            def g(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip().replace("\u200b", "")
                return v or None

            sensor_raw = g(i_sensor)
            sensor, sensor_raw_c, vendor = clean_sensor(sensor_raw)
            res_raw = g(i_res)
            res_w = res_h = res_text = None
            if res_raw:
                res_w, res_h, res_text = parse_resolution_hv(
                    res_raw.replace("×", "x").replace("*", "x").replace(",", "")
                )
            mp = parse_mp(g(i_mp) or "") or parse_mp(res_raw or "")
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)
            fps = parse_fps(g(i_fps))
            pixel = parse_pixel_um(g(i_pix) or "")
            optical = parse_optical(g(i_fmt))
            shutter = normalize_shutter(g(i_shut) or "")
            color, color_zh = map_color(model, g(i_mc))
            # Polarsens series override
            if "polarsens" in series_slug.lower() or "polar" in series_url.lower():
                color, color_zh = "Polarization", "偏振"

            series = series_from_model(model, series_slug, category)
            iface = map_interface(model, series_slug, category, page_text)

            is_board = category == "board" or model.upper().startswith(("DMM", "DFM"))
            remark_bits = []
            if is_board:
                remark_bits.append("board")
            if "polarsens" in series_slug.lower():
                remark_bits.append("Polarsens")
            if "ip67" in series_slug.lower() or "I67" in model.upper():
                remark_bits.append("IP67")

            results.append(
                {
                    "model": model,
                    "brand": "Imaging Source",
                    "series": series,
                    "category": category,
                    "product_name": model,
                    "sensor": sensor,
                    "sensor_raw": sensor_raw_c or sensor_raw,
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
                    "lens_mount": None,
                    "url": link or series_url,
                    "status": "online_series",
                    "source": "theimagingsource.com",
                    "scraped_at": today,
                    "remark": "; ".join(remark_bits) if remark_bits else None,
                }
            )
        if results:
            break  # first matching product table

    # Fallback: single-product page (e.g. 42-mp redirect)
    if not results:
        results.extend(
            parse_detail_fallback(html, url=series_url, category=category, series_slug=series_slug)
        )
    return results


def parse_detail_fallback(
    html: str,
    *,
    url: str,
    category: str,
    series_slug: str,
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    # model from title or h1
    title = ""
    if soup.title:
        title = soup.title.get_text(" ", strip=True)
    h1 = soup.find("h1")
    if h1:
        title = h1.get_text(" ", strip=True) + " " + title
    model = None
    m = MODEL_RE.search(title) or MODEL_RE.search(text[:3000])
    if m:
        model = clean_model(m.group(1))
    if not model:
        return []

    kv: dict[str, str] = {}
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True).replace("\u200b", "") for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2 and cells[0] and cells[1]:
                kv[cells[0].lower()] = cells[1]

    sensor_raw = (
        kv.get("sensor specification")
        or kv.get("sensor model")
        or kv.get("sensor")
        or ""
    )
    # full-page fallback (AFU pages bury sensor in prose)
    if not sensor_raw or len(sensor_raw) < 4:
        # Only accept concrete chip tokens (AFU420 page has no public chip id)
        m_s2 = re.search(
            r"\b((?:Sony\s+)?IMX\d+[A-Z]*|MT9\w+|AR\d+\w*|PYTHON\s*\d+)\b",
            text[:8000],
            re.I,
        )
        # Avoid nav noise (related IMX290 links on AFU page)
        if m_s2 and "AFU" not in (model or "").upper():
            sensor_raw = m_s2.group(1)
        elif m_s2 and re.search(r"Sensor Specification|Sensor Model", text[:8000], re.I):
            sensor_raw = m_s2.group(1)
        else:
            sensor_raw = ""
    sensor, sensor_raw_c, vendor = clean_sensor(sensor_raw)
    res_blob = kv.get("resolution") or ""
    # also video formats line for 42MP
    if not res_blob or "×" not in res_blob and "x" not in res_blob.lower():
        for k, v in kv.items():
            if "video format" in k or k == "resolution":
                res_blob = v or res_blob
                break
    res_w = res_h = res_text = None
    if res_blob:
        res_w, res_h, res_text = parse_resolution_hv(
            res_blob.replace("×", "x").replace(",", "")
        )
    # MP: prefer explicit "( 41.4 MP )" over bare width
    mp = None
    m_mp = re.search(r"\(\s*(\d+(?:\.\d+)?)\s*MP\s*\)", res_blob or "", re.I)
    if m_mp:
        mp = float(m_mp.group(1))
    if mp is None:
        mp = parse_mp(res_blob or "")
    # reject nonsense MP (e.g. parse_mp took horizontal res)
    if mp is not None and (mp > 200 or (res_w and mp >= float(res_w) * 0.5)):
        mp = round(res_w * res_h / 1e6, 2) if res_w and res_h else None
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    fps = parse_fps(kv.get("frame rate") or "")
    if fps is None:
        m_fps = re.search(r"@\s*(\d+(?:\.\d+)?)\s*fps", res_blob or "", re.I)
        if m_fps:
            fps = float(m_fps.group(1))
    shut_raw = kv.get("shutter") or ""
    # Prefer explicit Global/Rolling; ignore exposure-time ranges
    if re.search(r"global|rolling", shut_raw, re.I):
        shutter = normalize_shutter(shut_raw)
    elif re.search(r"\d+\s*/\s*[\d,]+\s*s", shut_raw, re.I):
        shutter = None
    else:
        shutter = normalize_shutter(shut_raw)
    # AFU420: page lists Rolling under optical interface
    if not shutter and re.search(r"AFU420", model or "", re.I):
        shutter = "Rolling"
    color, color_zh = map_color(model)
    series = series_from_model(model, series_slug, category)
    iface = map_interface(model, series_slug, category, text[:1500])
    pixel = None
    for k, v in kv.items():
        if "pixel" in k and "size" in k:
            pixel = parse_pixel_um(v)
            break
    optical = None
    for k, v in kv.items():
        if ("format" in k or "optical" in k) and "video" not in k:
            optical = parse_optical(v)
            if optical:
                break

    return [
        {
            "model": model,
            "brand": "Imaging Source",
            "series": series,
            "category": category,
            "product_name": model,
            "sensor": sensor,
            "sensor_raw": sensor_raw_c or sensor_raw or None,
            "chip_vendor_guess": vendor,
            "res_w": res_w,
            "res_h": res_h,
            "res_text": res_text,
            "pixel_um": pixel,
            "optical_format": optical,
            "shutter": shutter,
            "color": color,
            "color_zh": color_zh,
            "mp": mp,
            "fps": fps,
            "interface": iface,
            "lens_mount": None,
            "url": url,
            "status": "online_detail",
            "source": "theimagingsource.com",
            "scraped_at": date.today().isoformat(),
            "remark": "single-product page" if series_slug == "42-mp" else None,
        }
    ]


def fetch_all(
    from_cache: bool = False,
    max_series: int | None = None,
    delay: float = 0.15,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    series_list = discover_series(from_cache=from_cache)
    rows: list[dict[str, Any]] = []

    for i, (url, category, slug) in enumerate(series_list, 1):
        if max_series is not None and i > max_series:
            print(f"[stop] max-series={max_series}", flush=True)
            break
        cache_path = RAW_DIR / f"series_{category}_{slug}.html"
        html = None
        if from_cache and cache_path.exists() and cache_path.stat().st_size > 1000:
            html = cache_path.read_text(encoding="utf-8", errors="replace")
            print(f"[{i}/{len(series_list)}] cache {category}/{slug}", flush=True)
        else:
            print(f"[{i}/{len(series_list)}] GET {category}/{slug}", flush=True)
            r = http_get(url)
            if not r:
                continue
            # if redirected off product tree to discontinued, skip
            if "/discontinued" in r.url and "/product/" not in r.url:
                print("  skip discontinued", flush=True)
                continue
            html = r.text
            cache_path.write_text(html, encoding="utf-8", errors="replace")
            if delay:
                time.sleep(delay)

        part = parse_series_tables(
            html, series_url=url, category=category, series_slug=slug
        )
        print(f"  rows={len(part)}", flush=True)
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
            s = sum(
                1
                for f in ("res_w", "sensor", "fps", "interface", "optical_format", "color", "shutter")
                if x.get(f) not in (None, "")
            )
            # prefer Polarsens / unique listing when same SKU appears on general series page
            if x.get("color") == "Polarization" or "polarsens" in (x.get("series") or "").lower():
                s += 5
            if x.get("category") == "unique":
                s += 2
            if x.get("status") == "online_detail" and x.get("sensor"):
                s += 1
            return s

        if score(r) > score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
            # upgrade color/series if polar wins on equal completeness
            if r.get("color") == "Polarization" and prev.get("color") != "Polarization":
                prev["color"] = "Polarization"
                prev["color_zh"] = "偏振"
                if r.get("series"):
                    prev["series"] = r["series"]
                if r.get("remark"):
                    prev["remark"] = r["remark"]
                if r.get("url") and "polarsens" in (r.get("url") or ""):
                    prev["url"] = r["url"]
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "imagingsource_cameras.json"
    cpath = CLEAN_DIR / "imagingsource_cameras.csv"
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
                "brand": "Imaging Source",
                "count": len(rows),
                "source": "theimagingsource.com series tables",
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
            write_chips(build_index(with_s), prefix="imagingsource_sensors")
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
    ws.title = "ImagingSource面阵"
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
    ws.column_dimensions["U"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "The Imaging Source — 工业面阵相机（官网 series 表，含 board / Polarsens / Visus）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://www.theimagingsource.com/ (industrial + board + unique)"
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
    ws2["J9"] = "分类"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 10):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "imagingsource_cameras.xlsx"
    out2 = DESKTOP / "ImagingSource_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "ImagingSource_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Imaging Source area-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--max-series", type=int, default=None)
    ap.add_argument("--delay", type=float, default=0.15)
    args = ap.parse_args()

    rows = fetch_all(from_cache=args.from_cache, max_series=args.max_series, delay=args.delay)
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
    print("[series]", Counter(r.get("series") for r in rows).most_common(15), flush=True)
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
