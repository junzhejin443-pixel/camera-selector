"""
Emergent Vision Technologies industrial area-scan adapter.

Sources:
  - https://emergentvisiontec.com/page-sitemap1.xml
  - Product leaf pages under area-scan series (EROS HE, HR, HT, BOLT HB,
    XTREME HX, ZENITH HZ) with Sensor / Resolution / FPS tables

Skips line-scan (ACCEL/PACE/PINNACLE) and non-camera pages.

Usage:
  python -m scrapers.brands.emergent.adapter
  python -m scrapers.brands.emergent.adapter --from-cache
  python -m scrapers.brands.emergent.adapter --max-pages 25 --delay 0.12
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

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://emergentvisiontec.com"
SITEMAP = f"{BASE}/page-sitemap1.xml"
RAW_DIR = _ROOT / "storage" / "raw" / "emergent"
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

# Area-scan series path fragments (must match URL)
AREA_SERIES = {
    "eros-he-10gige-cameras-rdma-area-scan": ("EROS", "HE", "10GigE"),
    "hr-10gige-cameras-rdma-area-scan": ("HR", "HR", "10GigE"),
    "ht-10gige-cameras-rdma-area-scan": ("HT", "HT", "10GigE"),
    "bolt-hb-25gige-cameras-rdma-area-scan": ("BOLT", "HB", "25GigE"),
    "xtreme-hx-50gige-cameras-rdma-area-scan": ("XTREME", "HX", "50GigE"),
    "zenith-hz-100gige-cameras-rdma-area-scan": ("ZENITH", "HZ", "100GigE"),
}

LINE_SCAN_RE = re.compile(
    r"line-scan|accel-lb|pace-lr|pace-lt|pinnacle-lz|/lr-|/lb-|/lz-|/lt-",
    re.I,
)

MODEL_RE = re.compile(
    r"\b((?:HE|HB|HZ|HR|HT|HX|HS)-\d{2,6}(?:-[A-Z0-9]+)*)\b",
    re.I,
)


def http_get(url: str, tries: int = 4, timeout: int = 55) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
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


def series_info(url: str, model: str | None = None) -> tuple[str, str, str | None]:
    """Return (series_name, prefix, default_interface)."""
    u = (url or "").lower()
    for frag, (name, pref, iface) in AREA_SERIES.items():
        if frag in u:
            return name, pref, iface
    m = (model or "").upper()
    if m.startswith("HE-"):
        return "EROS", "HE", "10GigE"
    if m.startswith("HB-"):
        return "BOLT", "HB", "25GigE"
    if m.startswith("HZ-"):
        return "ZENITH", "HZ", "100GigE"
    if m.startswith("HX-"):
        return "XTREME", "HX", "50GigE"
    if m.startswith("HR-"):
        return "HR", "HR", "10GigE"
    if m.startswith("HT-"):
        return "HT", "HT", "10GigE"
    return "Emergent", "?", None


def map_interface(raw: str | None, series_iface: str | None = None, url: str | None = None) -> str | None:
    blob = f"{raw or ''} {url or ''}".lower().replace(" ", "")
    if "100g" in blob or "100gige" in blob:
        return "100GigE"
    if "50g" in blob or "50gige" in blob:
        return "50GigE"
    if "25g" in blob or "25gige" in blob:
        return "25GigE"
    if "10g" in blob or "10gige" in blob:
        return "10GigE"
    if "5gige" in blob or "5gbase" in blob:
        return "5GigE"
    if "2.5g" in blob:
        return "2.5GigE"
    if "gige" in blob:
        return "GigE"
    return series_iface


def color_from_sensor_token(token: str) -> tuple[str | None, str | None]:
    t = token.upper().replace(" ", "")
    # Sony Pregius: LLR mono, LQR color, MZR polar mono, MYR polar color
    if re.search(r"(MZR|MYR|POLAR)", t):
        return "Polarization", "偏振"
    if re.search(r"(LLR|LLJ|MONO|BW)", t) or t.endswith("M"):
        if re.search(r"LQR|LQJ|COLOR|C$", t):
            return "Color", "彩色"
        if "LLR" in t or "LLJ" in t or t.endswith("M") and "IMX" in t:
            return "Mono", "黑白"
    if re.search(r"(LQR|LQJ|COLOR)", t):
        return "Color", "彩色"
    if re.search(r"NIR|SWIR|UV", t):
        if "SWIR" in t:
            return "SWIR", "SWIR"
        if "UV" in t:
            return "UV", "UV"
        return "NIR", "NIR"
    return None, None


def map_color(
    sensors: list[str],
    page_text: str | None = None,
    model: str | None = None,
) -> tuple[str | None, str | None]:
    # multi-sensor with both mono+color → leave None (expanded separately)
    colors = set()
    for s in sensors:
        c, _ = color_from_sensor_token(s)
        if c:
            colors.add(c)
    if len(colors) == 1:
        c = next(iter(colors))
        zh = {"Mono": "黑白", "Color": "彩色", "Polarization": "偏振", "NIR": "NIR", "SWIR": "SWIR", "UV": "UV"}.get(c)
        return c, zh
    if len(colors) > 1:
        return None, None  # multi

    blob = f"{page_text or ''} {model or ''}".lower()
    if "polar" in blob:
        return "Polarization", "偏振"
    if re.search(r"\bnir\b|near.?infrared", blob):
        return "NIR", "NIR"
    if "swir" in blob:
        return "SWIR", "SWIR"
    if re.search(r"\buv\b|ultraviolet", blob):
        return "UV", "UV"
    if re.search(r"\bmono\b|monochrome|black.?and.?white", blob) and "color" not in blob:
        return "Mono", "黑白"
    if re.search(r"\bcolor\b|colour|bayer", blob) and "mono" not in blob:
        return "Color", "彩色"
    return None, None


def clean_sensor_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    text = re.sub(r"\s+", " ", raw).strip()
    out: list[str] = []
    for m in re.finditer(
        r"\b((?:Sony\s+)?IMX\d+[A-Z0-9]*|"
        r"GSPRINT\d+[A-Z0-9]*|GMAX\d+[A-Z0-9]*|GL\d+[A-Z0-9]*|"
        r"CMV\d+|PYTHON\s*\d+|AR\d+[A-Z0-9]*)\b",
        text,
        re.I,
    ):
        code = re.sub(r"^Sony\s+", "", m.group(1), flags=re.I)
        code = re.sub(r"\s+", "", code)
        if code.upper().startswith("IMX"):
            code = code.upper()
        out.append(code)
    # dedupe preserve order
    seen: set[str] = set()
    uniq = []
    for x in out:
        k = x.upper()
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


def primary_sensor(sensors: list[str]) -> tuple[str | None, str | None, str | None]:
    if not sensors:
        return None, None, None
    # prefer base IMX without polar suffix for display, else first
    code = sensors[0]
    # if multiple IMX250* variants, use base IMX250
    bases = []
    for s in sensors:
        m = re.match(r"(IMX\d+)", s, re.I)
        if m:
            bases.append(m.group(1).upper())
    if bases and len(set(bases)) == 1:
        code = bases[0]
    vendor = guess_sensor_vendor(code)
    if vendor in (None, "Unknown") and re.search(r"GSPRINT|GMAX|Gpixel", " ".join(sensors), re.I):
        vendor = "Gpixel"
    raw = " / ".join(sensors)
    return code, raw, vendor


def parse_optical(sensor_type: str | None) -> str | None:
    if not sensor_type:
        return None
    # 11.1mm CMOS (Type 2/3)
    m = re.search(r"Type\s*([0-9./]+)", sensor_type, re.I)
    if m:
        return fix_optical_format(m.group(1))
    m2 = re.search(r"([0-9.]+)\s*mm", sensor_type, re.I)
    if m2:
        return f"{m2.group(1)}mm"
    return None


def model_from_url_and_page(url: str, soup: BeautifulSoup) -> str | None:
    slug = url.rstrip("/").split("/")[-1]
    # he-5000-s → HE-5000-S
    if re.match(r"^(he|hb|hz|hr|ht|hx|hs)-", slug, re.I):
        return slug.upper()
    h1 = soup.find("h1")
    if h1:
        m = MODEL_RE.search(h1.get_text(" ", strip=True))
        if m:
            return m.group(1).upper()
    if soup.title:
        m = MODEL_RE.search(soup.title.get_text(" ", strip=True))
        if m:
            return m.group(1).upper()
    return slug.upper() if slug else None


def is_area_scan_product_url(url: str) -> bool:
    if LINE_SCAN_RE.search(url):
        return False
    if "/products/" not in url:
        return False
    # leaf: /products/{series}/{model}/
    parts = [p for p in url.replace(BASE, "").split("/") if p]
    if len(parts) < 3 or parts[0] != "products":
        return False
    series_slug = parts[1].lower()
    if series_slug not in AREA_SERIES:
        return False
    model_slug = parts[2]
    # skip series-only (already len>=3)
    if model_slug in AREA_SERIES:
        return False
    return True


def fetch_product_urls(from_cache: bool = False) -> list[str]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache = RAW_DIR / "product_urls.json"
    if from_cache and cache.exists():
        urls = json.loads(cache.read_text(encoding="utf-8"))
        print(f"[sitemap] cache {len(urls)} urls", flush=True)
        return urls

    r = http_get(SITEMAP)
    if not r:
        # fallback index
        r = http_get(f"{BASE}/sitemaps.xml")
        if r:
            locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
            for loc in locs:
                if "page-sitemap" in loc:
                    r = http_get(loc)
                    break
    if not r:
        return []
    (RAW_DIR / "page-sitemap1.xml").write_text(r.text, encoding="utf-8", errors="replace")
    locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
    urls = sorted({u.rstrip("/") + "/" for u in locs if is_area_scan_product_url(u)})
    cache.write_text(json.dumps(urls, indent=2), encoding="utf-8")
    print(f"[sitemap] area-scan product pages: {len(urls)}", flush=True)
    return urls


def parse_spec_table(soup: BeautifulSoup) -> dict[str, str]:
    kv: dict[str, str] = {}
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True).replace("\xa0", " ") for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue
        # 2-col key-value
        two_col = all(len(r) >= 2 for r in rows[: min(5, len(rows))])
        # skip download tables
        header0 = " ".join(rows[0]).lower()
        if "download" in header0 or "description" in header0 and "file" in header0:
            continue
        if two_col and "model" not in header0:
            for row in rows:
                if len(row) < 2:
                    continue
                k = row[0].strip().rstrip("*").lower()
                v = row[1].strip()
                if k and v and len(k) < 60:
                    if k not in kv or len(v) > len(kv[k]):
                        kv[k] = v
        # if we got sensor+resolution, good enough
        if "sensor" in kv and "resolution" in kv:
            break
    return kv


def expand_chroma_rows(
    base: dict[str, Any],
    sensors: list[str],
) -> list[dict[str, Any]]:
    """If multiple chroma-tagged sensors, emit mono/color/polar rows."""
    if len(sensors) <= 1:
        return [base]

    groups: dict[str, list[str]] = {}
    for s in sensors:
        c, _ = color_from_sensor_token(s)
        if not c:
            # untagged — attach to mono default bucket
            c = "_base"
        groups.setdefault(c, []).append(s)

    real = {k: v for k, v in groups.items() if k != "_base"}
    if len(real) <= 1:
        # single chroma type or untagged only
        if real:
            c = next(iter(real))
            base["color"] = c
            base["color_zh"] = {
                "Mono": "黑白",
                "Color": "彩色",
                "Polarization": "偏振",
                "NIR": "NIR",
                "SWIR": "SWIR",
                "UV": "UV",
            }.get(c)
            base["sensor"] = real[c][0] if len(real[c]) == 1 else re.sub(r"(IMX\d+).*", r"\1", real[c][0], flags=re.I)
            base["sensor_raw"] = " / ".join(sensors)
        return [base]

    out = []
    for c, slist in real.items():
        row = dict(base)
        code = slist[0]
        m = re.match(r"(IMX\d+)", code, re.I)
        # keep full token for polar/color distinction
        row["sensor"] = code if c == "Polarization" else (m.group(1).upper() if m else code)
        row["sensor_raw"] = " / ".join(slist)
        row["chip_vendor_guess"] = guess_sensor_vendor(row["sensor"])
        row["color"] = c
        row["color_zh"] = {
            "Mono": "黑白",
            "Color": "彩色",
            "Polarization": "偏振",
            "NIR": "NIR",
            "SWIR": "SWIR",
            "UV": "UV",
        }.get(c)
        # model suffix for uniqueness when multi-chroma same base SKU
        if c == "Mono":
            row["model"] = base["model"]  # keep base; color differs
            row["remark"] = _merge_remark(base.get("remark"), "chroma=Mono")
        elif c == "Color":
            row["remark"] = _merge_remark(base.get("remark"), "chroma=Color")
        elif c == "Polarization":
            row["remark"] = _merge_remark(base.get("remark"), f"chroma=Polar; {code}")
        out.append(row)
    return out


def _merge_remark(a: str | None, b: str | None) -> str | None:
    parts = [x for x in (a, b) if x]
    return "; ".join(parts) if parts else None


def parse_product_page(html: str, url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    # URL slug is canonical SKU (many HT pages have wrong H1/body from CMS)
    slug = url.rstrip("/").split("/")[-1]
    url_model = slug.upper() if re.match(r"^(he|hb|hz|hr|ht|hx|hs)-", slug, re.I) else None
    model = url_model or model_from_url_and_page(url, soup)
    if not model:
        return []

    h1_model = None
    if soup.find("h1"):
        m = MODEL_RE.search(soup.find("h1").get_text(" ", strip=True))
        if m:
            h1_model = m.group(1).upper()
    remark_bits: list[str] = []
    content_mismatch = False
    if h1_model and url_model:
        up = url_model.split("-")[0]
        hp = h1_model.split("-")[0]
        if h1_model != url_model:
            remark_bits.append(f"page_h1={h1_model}")
        if up != hp:
            content_mismatch = True
            remark_bits.append("cms_content_mismatch")

    series, _pref, series_iface = series_info(url, model)
    series2, _p2, iface2 = series_info("", model)
    if series2 != "Emergent":
        series, series_iface = series2, iface2 or series_iface

    desc = ""
    for m in soup.find_all("meta"):
        if m.get("property") == "og:description" or m.get("name") == "description":
            desc = m.get("content") or ""
            break

    kv: dict[str, str] = {}
    # Only trust full spec table when H1 family matches URL family
    if not content_mismatch:
        kv = parse_spec_table(soup)
    else:
        # og:description often still describes the correct URL product
        if desc and url_model and url_model.replace("-", "").lower() in re.sub(
            r"[\s\-]", "", desc
        ).lower():
            pass  # use desc below
        elif desc and re.search(re.escape(url_model.split("-")[0]), desc, re.I):
            pass
        # still try table as last resort but mark unreliable
        kv = parse_spec_table(soup)
        remark_bits.append("specs_may_be_from_wrong_product")

    def fill_from_desc(d: str) -> None:
        if not d:
            return
        m_res = re.search(r"(\d[\d,]*\s*[x×]\s*\d[\d,]*)", d)
        if m_res:
            kv.setdefault("resolution", m_res.group(1))
        m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", d, re.I)
        if m_fps:
            kv.setdefault("max frame rate", m_fps.group(0))
        m_s = re.search(r"(IMX\d+[A-Z]*|GSPRINT\d+|GMAX\d+)", d, re.I)
        if m_s:
            kv.setdefault("sensor", m_s.group(1))
        m_mp = re.search(r"(\d+(?:\.\d+)?)\s*MP\b", d, re.I)
        if m_mp:
            kv.setdefault("megapixels", m_mp.group(0))

    if not kv.get("sensor") or not kv.get("resolution") or not kv.get("megapixels"):
        fill_from_desc(desc)
    if not kv.get("megapixels") or not kv.get("max frame rate") or not kv.get("sensor"):
        fill_from_desc(desc)

    sensors = clean_sensor_list(kv.get("sensor"))
    sensor, sensor_raw, vendor = primary_sensor(sensors)
    res_raw = kv.get("resolution") or ""
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(
            res_raw.replace("×", "x").replace(",", "")
        )
    mp = parse_mp(kv.get("megapixels") or "") or parse_mp(res_raw)
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    fps = parse_fps(kv.get("max frame rate") or kv.get("frame rate") or "")
    pixel = parse_pixel_um(kv.get("cell size") or kv.get("pixel size") or "")
    shutter = normalize_shutter(kv.get("shutter") or "")
    if not shutter:
        shutter = "Global"
        remark_bits.append("shutter=default Global")
    optical = parse_optical(kv.get("sensor type") or "")
    # Interface always from model series (not mismatched page body)
    iface = series_iface or map_interface(kv.get("interface"), None, url)
    mount = kv.get("standard mount") or kv.get("standard mounts") or kv.get("lens mount")
    page_text = desc + " " + ("" if content_mismatch else soup.get_text(" ", strip=True)[:2000])
    color, color_zh = map_color(sensors, page_text, model)

    title = f"{model}"
    if soup.find("h1") and not content_mismatch:
        title = soup.find("h1").get_text(" ", strip=True)
    elif soup.title and not content_mismatch:
        title = soup.title.get_text(" ", strip=True)
    else:
        title = model

    base: dict[str, Any] = {
        "model": model,
        "brand": "Emergent",
        "series": series,
        "category": "area-scan",
        "product_name": title or model,
        "sensor": sensor,
        "sensor_raw": sensor_raw or kv.get("sensor"),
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
        "lens_mount": mount,
        "url": url,
        "status": "online_detail",
        "source": "emergentvisiontec.com",
        "scraped_at": date.today().isoformat(),
        "remark": "; ".join(remark_bits) if remark_bits else None,
    }
    # multi-chroma expand only when content is trusted
    if content_mismatch:
        return [base]
    return expand_chroma_rows(base, sensors)


def fetch_all(
    from_cache: bool = False,
    max_pages: int | None = None,
    delay: float = 0.15,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    urls = fetch_product_urls(from_cache=from_cache)
    rows: list[dict[str, Any]] = []
    pages_dir = RAW_DIR / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    for i, url in enumerate(urls, 1):
        if max_pages is not None and i > max_pages:
            print(f"[stop] max-pages={max_pages}", flush=True)
            break
        slug = url.rstrip("/").split("/")[-1]
        cache_path = pages_dir / f"{slug}.html"
        html = None
        if from_cache and cache_path.exists() and cache_path.stat().st_size > 1000:
            html = cache_path.read_text(encoding="utf-8", errors="replace")
            print(f"[{i}/{len(urls)}] cache {slug}", flush=True)
        else:
            print(f"[{i}/{len(urls)}] GET {slug}", flush=True)
            r = http_get(url)
            if not r:
                continue
            html = r.text
            cache_path.write_text(html, encoding="utf-8", errors="replace")
            if delay:
                time.sleep(delay)
        part = parse_product_page(html, url)
        print(f"  rows={len(part)} model={part[0]['model'] if part else '-'}", flush=True)
        rows.extend(part)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        # include color in key when multi-chroma expansions share base model
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        col = r.get("color") or ""
        key = f"{key}|{col}"
        if not key or key == "|":
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "sensor", "fps", "interface", "optical_format", "shutter", "pixel_um")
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
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or "", r.get("color") or ""))
    jpath = CLEAN_DIR / "emergent_cameras.json"
    cpath = CLEAN_DIR / "emergent_cameras.csv"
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
                "brand": "Emergent",
                "count": len(rows),
                "source": "emergentvisiontec.com sitemap + product pages",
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
            write_chips(build_index(with_s), prefix="emergent_sensors")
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
    ws.title = "Emergent面阵"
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
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["E"].width = 40
    ws.column_dimensions["U"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Emergent Vision Technologies — 工业面阵相机（已排除线扫）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://emergentvisiontec.com/ (sitemap + product pages)"
    ws2["A8"] = "系列: EROS HE / HR / HT (10GigE), BOLT HB (25GigE), XTREME HX (50GigE), ZENITH HZ (100GigE)"
    ws2["A10"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G10"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 11):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "emergent_cameras.xlsx"
    out2 = DESKTOP / "Emergent_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Emergent_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Emergent area-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--delay", type=float, default=0.15)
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
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
