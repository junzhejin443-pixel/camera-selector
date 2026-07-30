"""
CIS Corporation area-scan camera adapter — official product list + detail tables.

Source:
  https://www.ciscorp.co.jp/en/product/camera
  Detail pages contain multi-model spec tables (Mono/Color/HS variants).

Scope: VCC-* industrial area-scan only (skip DCC broadcast PoV, SCM smart/ToF).

Usage:
  python -m scrapers.brands.cis.adapter
  python -m scrapers.brands.cis.adapter --include-offline
  python -m scrapers.brands.cis.adapter --max-pages 10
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
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.ciscorp.co.jp"
LIST_URL = f"{BASE}/en/product/camera"
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "cis"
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


def http_get(url: str, tries: int = 5, timeout: int = 50) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i * 0.5)
    raise RuntimeError(f"GET failed {url}: {last}")


def series_from_model(model: str) -> str:
    m = (model or "").upper().replace(" ", "")
    # Prefer meaningful families
    for pat in [
        r"(VCC-SXCXP)",
        r"(VCC-SXCL)",
        r"(VCC-VCXP)",
        r"(VCC-VCL)",
        r"(VCC-GCXP)",
        r"(VCC-FC)",
        r"(VCC-HD\d*)",
        r"(VCC-\d+CXP)",
        r"(VCC-\d+CL)",
        r"(VCC-\d+U)",
        r"(VCC-\d+CoF)",
        r"(VCC-\d+COF)",
        r"(VCC-\d+GE)",
        r"(VCC-4K\w*)",
        r"(VCC-8K\w*)",
        r"(VCC-[A-Z]+\d*)",
    ]:
        mm = re.match(pat, m, re.I)
        if mm:
            return mm.group(1).replace("COF", "CoF")
    pref = re.match(r"(VCC-[A-Z0-9]+)", m)
    return pref.group(1) if pref else "CIS"


def map_interface(raw: str | None, model: str | None = None) -> str | None:
    raw_s = (raw or "").strip()
    mu = (model or "").upper()
    low = f"{raw_s} {mu}".lower().replace(" ", "").replace("-", "").replace("_", "")

    # Model-code first (reliable for CIS VCC naming)
    if "COF" in mu:
        return "CXP-over-Fiber"
    if re.search(r"CXP\d*HS|CXPHS|CXP", mu):
        if "CXP12" in low or re.search(r"CXP-?12", raw_s, re.I):
            return "CXP12"
        if re.search(r"CXP6|CXP-?6", f"{raw_s}{mu}", re.I):
            return "CXP6"
        if re.search(r"CXP3|CXP-?3", f"{raw_s}{mu}", re.I):
            return "CXP3"
        return "CXP"
    if re.search(r"CL\d|VCL|SXCL", mu) and "CXP" not in mu:
        return "CL"
    if re.search(r"U\d{2,3}", mu):
        if "101" in mu or "10g" in low or "10gbps" in low:
            return "USB10"
        if "051" in mu or "5g" in low or "5gbps" in low:
            return "USB5"
        return "USB3"

    # Spec text
    if "coaxpressoverfiber" in low or "overfiber" in low:
        return "CXP-over-Fiber"
    if "cxp12" in low:
        return "CXP12"
    if "cxp6" in low:
        return "CXP6"
    if "cxp3" in low:
        return "CXP3"
    if "coaxpress" in low or re.search(r"\bcxp\b", raw_s, re.I):
        return "CXP"
    if "camera link" in raw_s.lower() or raw_s.upper() in {"CL", "CAMERA LINK"}:
        return "CL"
    if "usb" in low:
        if "10" in low:
            return "USB10"
        if "5gbps" in low or re.search(r"usb\s*5", raw_s, re.I):
            return "USB5"
        return "USB3"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "slvs" in low:
        return "SLVS-EC"
    if "sdi" in low and len(raw_s) < 40:
        return "SDI"
    if "mipi" in low and len(raw_s) < 40:
        return "MIPI"
    # refuse prose descriptions as interface
    if raw_s and len(raw_s) <= 32 and not re.search(r"camera|resolution|fps|cmos", raw_s, re.I):
        return raw_s
    return None


def map_color(raw: str | None, model: str | None = None) -> tuple[str | None, str | None]:
    s = f"{raw or ''} {model or ''}".upper()
    if "NIR" in s or "NEAR IR" in s:
        return "NIR", "NIR"
    if "SWIR" in s:
        return "SWIR", "SWIR"
    if re.search(r"\bSW\b", s) or s.endswith("SW") or "SW" in (model or "").upper()[-3:]:
        # polarized / special SW suffix on CIS (e.g. VCC-5CXP1SW)
        if "SW" in (model or "").upper() and "MONO" not in s and "COLOR" not in s:
            # often SW = polarization or special; keep as Polarization if noted
            if "POLAR" in s:
                return "Polarization", "偏振"
    if "MONO" in s or "B/W" in s or "B&W" in s or "BLACK" in s:
        return "Mono", "黑白"
    if "COLOR" in s or "COLOUR" in s or "BAYER" in s or "RGB" in s:
        return "Color", "彩色"
    # model suffix M/R common on CIS
    mu = (model or "").upper().replace(" ", "")
    if mu.endswith("M") or mu.endswith("MHS") or re.search(r"M(?:HS)?$", mu):
        if not mu.endswith("CM") and "CXP" not in mu[-4:]:
            # ends with M or MHS after digits/interface
            if re.search(r"(?:CXP|CL|U|COF)\d*[A-Z]*M(?:HS)?$", mu) or re.search(
                r"M(?:HS)?$", mu
            ):
                if re.search(r"R(?:HS)?$", mu):
                    pass
                elif re.search(r"M(?:HS)?$", mu) and not re.search(r"R(?:HS)?$", mu):
                    # R vs M: if ends with R → color; M → mono
                    if re.search(r"[0-9A-Z]M(?:HS)?$", mu) and "R" not in mu[-4:]:
                        return "Mono", "黑白"
    if re.search(r"R(?:HS)?$", mu) and not mu.endswith("IR"):
        return "Color", "彩色"
    if re.search(r"M(?:HS)?$", mu):
        return "Mono", "黑白"
    n = normalize_color(raw)
    if n == "Mono":
        return "Mono", "黑白"
    if n == "Color":
        return "Color", "彩色"
    return n, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    s = re.sub(r"\s*CMOS.*$", "", s, flags=re.I).strip()
    s = s.replace("　", " ").replace("type", "").strip()
    s = re.sub(r"\s*\(GS\)\s*", "", s, flags=re.I).strip()
    if not s:
        return None
    # 1.1 → 1.1"; 1/2.9 already fractional
    if re.fullmatch(r"[\d.]+", s):
        return fix_optical_format(s) or f'{s}"'
    if re.match(r"\d+/\d+", s) or s.upper().startswith("APS") or "medium" in s.lower():
        return fix_optical_format(s) or s
    return fix_optical_format(s) or s


def clean_model_token(tok: str) -> str | None:
    t = re.sub(r"\s+", " ", (tok or "").strip())
    t = re.sub(r"NewProduct", "", t, flags=re.I).strip()
    if not t or t.lower() in {"color/mono", "model", ""}:
        return None
    # keep VCC-... only
    m = re.search(r"(VCC-[A-Za-z0-9\-]+)", t, re.I)
    if m:
        return m.group(1).upper().replace("COF", "CoF")  # normalize later
    return None


def expand_header_models(tok: str) -> list[str]:
    """Expand 'VCC-20U051 M/R' → [VCC-20U051M, VCC-20U051R]."""
    raw = re.sub(r"\s+", " ", (tok or "").strip())
    raw = re.sub(r"NewProduct", "", raw, flags=re.I).strip()
    # M/R combined column
    m = re.match(r"(VCC-[A-Za-z0-9\-]+)\s*M\s*/\s*R\b", raw, re.I)
    if m:
        base = m.group(1).upper().rstrip("MR")
        return [f"{base}M", f"{base}R"]
    m = re.match(r"(VCC-[A-Za-z0-9\-]+)\s*/\s*(VCC-[A-Za-z0-9\-]+)", raw, re.I)
    if m:
        return [m.group(1).upper(), m.group(2).upper()]
    one = clean_model_token(raw)
    return [one] if one else []


def parse_list_cards(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    seen_href: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].split("?")[0]
        if not re.search(r"/product/camera/vcc-", href, re.I):
            continue
        if href in seen_href:
            continue
        seen_href.add(href)
        h5 = a.find("h5")
        label = h5.get_text(" ", strip=True) if h5 else a.get_text(" ", strip=True)
        label = re.sub(r"\s+", " ", label).replace("NewProduct", "").strip()
        spans = [s.get_text(strip=True) for s in a.find_all("span")]
        desc = a.find("p")
        desc_t = desc.get_text(" ", strip=True) if desc else ""
        color_hint = spans[0] if spans else None
        optical_hint = spans[1] if len(spans) > 1 else None
        url = urljoin(BASE, href)
        # may list dual models on one card
        models = re.findall(r"VCC-[A-Za-z0-9\-]+", label, re.I)
        if not models:
            slug = href.rstrip("/").split("/")[-1]
            models = [slug.upper().replace("VCC-", "VCC-")]
            if not models[0].upper().startswith("VCC"):
                models = [f"VCC-{slug.upper()}"] if not slug.upper().startswith("VCC") else [slug.upper()]
        for model in models:
            model = model.upper()
            # normalize CoF casing
            model = re.sub(r"COF", "CoF", model, flags=re.I)
            color, color_zh = map_color(color_hint, model)
            fps = parse_fps(desc_t) or parse_fps(label)
            iface = map_interface(desc_t + " " + label, model)
            out.append(
                {
                    "model": model,
                    "brand": "CIS",
                    "series": series_from_model(model),
                    "category": "VCC",
                    "product_name": model,
                    "sensor": None,
                    "sensor_raw": None,
                    "chip_vendor_guess": None,
                    "res_w": None,
                    "res_h": None,
                    "res_text": None,
                    "pixel_um": None,
                    "optical_format": map_optical(optical_hint),
                    "shutter": None,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": None,
                    "fps": fps,
                    "interface": iface,
                    "lens_mount": None,
                    "url": url,
                    "docs_url": None,
                    "source": "ciscorp.co.jp/list",
                    "status": "online_list",
                    "scraped_at": date.today().isoformat(),
                    "remark": desc_t[:120] if desc_t else None,
                    "_detail_url": url,
                }
            )
    return out


def _table_header_models(table: Tag) -> list[tuple[int, str]]:
    rows = table.find_all("tr")
    if not rows:
        return []
    # find header row with model names
    for tr in rows[:4]:
        cells = tr.find_all(["th", "td"])
        models: list[tuple[int, str]] = []
        for i, c in enumerate(cells):
            text = c.get_text(" ", strip=True)
            for tok in expand_header_models(text):
                models.append((i, tok))
        if len(models) >= 1 and any("VCC-" in m for _, m in models):
            return models
    return []


def _row_label(tr: Tag) -> str:
    cells = tr.find_all(["th", "td"])
    if not cells:
        return ""
    return cells[0].get_text(" ", strip=True)


def parse_detail_page(html: str, page_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        models = _table_header_models(table)
        if not models:
            continue
        # collect labeled rows
        labels: dict[str, list[str]] = {}
        for tr in table.find_all("tr")[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) < 2:
                continue
            lab = cells[0].strip().lower()
            labels[lab] = cells

        def col_val(label_keys: list[str], col_idx: int) -> str | None:
            # Prefer earlier keys in label_keys list
            for lk in label_keys:
                for k, cells in labels.items():
                    if lk in k:
                        if col_idx < len(cells):
                            v = cells[col_idx].strip()
                            if v and v not in {"-", "—", "N/A"}:
                                return v
            return None

        for col_idx, model in models:
            color_raw = col_val(["color/mono", "color/mono", "mono"], col_idx)
            res_raw = col_val(["effective pixels", "resolution"], col_idx)
            fps_raw = col_val(["fps@max", "fps"], col_idx)
            sensor_raw = col_val(["sensor model", "sensor"], col_idx)
            shutter_raw = col_val(["shutter type", "shutter"], col_idx)
            optical_raw = col_val(["imager size", "sensor size"], col_idx)
            pixel_raw = col_val(["pixel size"], col_idx)
            iface_raw = col_val(["interface"], col_idx)
            mount_raw = col_val(["lens mount"], col_idx)

            # resolution: prefer Effective Pixels (may be 728(H) × 544(V))
            res_w = res_h = res_text = None
            if res_raw:
                cleaned = (
                    res_raw.replace(",", "")
                    .replace("（", "(")
                    .replace("）", ")")
                    .replace("×", "x")
                    .replace("*", "x")
                )
                mres = re.search(
                    r"(\d{3,5})\s*(?:\(\s*H\s*\))?\s*[xX]\s*(\d{3,5})",
                    cleaned,
                )
                if mres:
                    res_w, res_h = int(mres.group(1)), int(mres.group(2))
                    res_text = f"{res_w}x{res_h}"
                else:
                    res_w, res_h, res_text = parse_resolution_hv(cleaned)

            # sensor PN
            sensor = None
            if sensor_raw:
                sfix = re.sub(r"(Python|PYTHON)\s+([0-9A-Z])", r"PYTHON\2", sensor_raw, flags=re.I)
                sfix = re.sub(r"(IMX)\s+(\d)", r"IMX\2", sfix, flags=re.I)
                sfix = re.sub(r"(GMAX)\s+(\d)", r"GMAX\2", sfix, flags=re.I)
                sfix = re.sub(r"(XGS)\s+(\d)", r"XGS\2", sfix, flags=re.I)
                sm = re.search(
                    r"(IMX[\w\-]+|PYTHON[\w\-]+|GMAX[\w\-]+|CMV[\w\-]+|"
                    r"LI\d+[\w]*|EV[\w\-]+|AR[\w\-]+|GSPRINT[\w\-]+|"
                    r"GSENSE[\w\-]+|CHR[\w\-]+|XGS[\w\-]+)",
                    sfix,
                    re.I,
                )
                sensor = sm.group(1) if sm else sensor_raw.split()[0]
                if sensor and sensor.lower() == "python":
                    sm2 = re.search(r"python\s*[-_]?(\d[\w\-]*)", sensor_raw, re.I)
                    if sm2:
                        sensor = f"PYTHON{sm2.group(1)}"
                if sensor and sensor.upper() == "GMAX":
                    sm2 = re.search(r"gmax\s*[-_]?(\d[\w\-]*)", sensor_raw, re.I)
                    if sm2:
                        sensor = f"GMAX{sm2.group(1)}"
            vendor = guess_sensor_vendor(sensor)
            if sensor and sensor.upper().startswith("LI"):
                vendor = "Canon"
            if sensor and sensor.upper().startswith("PYTHON"):
                vendor = "onsemi"
            if sensor and sensor.upper().startswith("XGS"):
                vendor = "onsemi"

            color, color_zh = map_color(color_raw, model)
            # SW suffix
            if model.upper().endswith("SW") or "SW" in model.upper()[-4:]:
                if "POLAR" in (sensor_raw or "").upper() or "POLAR" in page_url.upper():
                    color, color_zh = "Polarization", "偏振"

            fps = parse_fps(fps_raw)
            # if multiple fps, parse_fps takes first — good enough
            pixel_um = parse_pixel_um(pixel_raw)
            optical = map_optical(optical_raw)
            shutter = normalize_shutter(shutter_raw)
            iface = map_interface(iface_raw, model)
            mp = round(res_w * res_h / 1e6, 2) if res_w and res_h else parse_mp(res_raw)

            # skip line-scan
            if res_w and res_h and res_h <= 4 and res_w >= 512:
                continue
            blob = soup.get_text(" ", strip=True).lower()
            if "line scan" in blob and "area" not in (page_url or ""):
                # only skip if model explicitly line
                if re.search(r"line\s*scan", blob[:500]):
                    pass  # pages are area cameras

            out.append(
                {
                    "model": model,
                    "brand": "CIS",
                    "series": series_from_model(model),
                    "category": "VCC",
                    "product_name": model,
                    "sensor": sensor,
                    "sensor_raw": sensor_raw,
                    "chip_vendor_guess": vendor,
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel_um,
                    "optical_format": optical,
                    "shutter": shutter,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": fps,
                    "interface": iface,
                    "lens_mount": mount_raw,
                    "url": page_url,
                    "docs_url": None,
                    "source": "ciscorp.co.jp/detail",
                    "status": "online_detail",
                    "scraped_at": date.today().isoformat(),
                    "remark": None,
                }
            )
        if out:
            break  # first good table
    return out


def fetch_all(max_pages: int | None = None, delay: float = 0.25) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[list] GET {LIST_URL}", flush=True)
    r = http_get(LIST_URL)
    (RAW_DIR / "camera_list.html").write_text(r.text, encoding="utf-8", errors="ignore")
    list_rows = parse_list_cards(r.text)
    print(f"[list] vcc cards/models={len(list_rows)}", flush=True)

    detail_urls = []
    seen = set()
    for row in list_rows:
        u = row.get("_detail_url") or row.get("url")
        if u and u not in seen:
            seen.add(u)
            detail_urls.append(u)
    if max_pages:
        detail_urls = detail_urls[:max_pages]

    detail_rows: list[dict[str, Any]] = []
    for i, url in enumerate(detail_urls, 1):
        slug = url.rstrip("/").split("/")[-1]
        try:
            print(f"[detail] {i}/{len(detail_urls)} {slug}", flush=True)
            rr = http_get(url)
            (RAW_DIR / f"detail_{slug}.html").write_text(
                rr.text, encoding="utf-8", errors="ignore"
            )
            part = parse_detail_page(rr.text, url)
            print(f"  models={len(part)}", flush=True)
            detail_rows.extend(part)
            time.sleep(delay)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)

    # merge: prefer detail, fill from list
    by_model: dict[str, dict[str, Any]] = {}
    for r0 in list_rows:
        key = (r0.get("model") or "").upper()
        if key:
            by_model[key] = {k: v for k, v in r0.items() if not k.startswith("_")}
    for r1 in detail_rows:
        key = (r1.get("model") or "").upper()
        if not key:
            continue
        if key in by_model:
            base = by_model[key]
            for k, v in r1.items():
                if v not in (None, "") and (base.get(k) in (None, "") or k in {
                    "sensor", "sensor_raw", "res_w", "res_h", "res_text",
                    "pixel_um", "fps", "shutter", "optical_format", "lens_mount",
                    "chip_vendor_guess", "mp", "status", "source",
                }):
                    base[k] = v
            base["status"] = "online_detail"
            base["source"] = "ciscorp.co.jp/detail"
        else:
            by_model[key] = r1

    rows = list(by_model.values())
    fill_from_siblings(rows)
    return rows


def fill_from_siblings(rows: list[dict[str, Any]]) -> None:
    """Copy res/sensor/fps from same-family siblings when detail table omitted a variant."""
    by_url: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        u = (r.get("url") or "").split("?")[0]
        by_url.setdefault(u, []).append(r)
    fill_keys = [
        "sensor",
        "sensor_raw",
        "chip_vendor_guess",
        "res_w",
        "res_h",
        "res_text",
        "pixel_um",
        "optical_format",
        "shutter",
        "mp",
        "fps",
        "lens_mount",
        "interface",
    ]
    for group in by_url.values():
        donors = [r for r in group if r.get("res_w") and r.get("sensor")]
        if not donors:
            continue
        donor = donors[0]
        for r in group:
            if r.get("res_w") and r.get("sensor"):
                continue
            for k in fill_keys:
                if r.get(k) in (None, "") and donor.get(k) not in (None, ""):
                    r[k] = donor[k]
            if r.get("status") == "online_list":
                r["status"] = "online_detail_inferred"
                r["remark"] = ((r.get("remark") or "") + "; specs from sibling on same page").strip("; ")


def load_offline(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    wb = load_workbook(path, data_only=True)
    ws = wb["总表"] if "总表" in wb.sheetnames else wb.active
    hdr = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    idx = {str(h).strip(): i for i, h in enumerate(hdr) if h}

    def cell(row: tuple, key: str) -> Any:
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else None

    out: list[dict[str, Any]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        brand = cell(row, "品牌")
        if not brand or str(brand).strip().upper() != "CIS":
            continue
        model = str(cell(row, "型号") or "").strip()
        if not model:
            continue
        res_raw = cell(row, "分辨率")
        res_w = res_h = res_text = None
        if res_raw:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        color_raw = cell(row, "颜色")
        color = normalize_color(str(color_raw) if color_raw else None)
        color_zh = None
        if color == "Mono":
            color_zh = "黑白"
        elif color == "Color":
            color_zh = "彩色"
        elif color:
            color_zh = str(color_raw)
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor else None
        iface_raw = cell(row, "接口")
        out.append(
            {
                "model": model,
                "brand": "CIS",
                "series": series_from_model(model),
                "category": "offline_0531",
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": guess_sensor_vendor(sensor_s),
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell(row, "像元大小")),
                "optical_format": fix_optical_format(cell(row, "光学接口")),
                "shutter": normalize_shutter(cell(row, "曝光模式")),
                "color": color,
                "color_zh": color_zh,
                "mp": parse_mp(cell(row, "像素数")),
                "fps": parse_fps(cell(row, "帧率")),
                "interface": map_interface(str(iface_raw) if iface_raw else None, model),
                "lens_mount": None,
                "url": LIST_URL,
                "docs_url": None,
                "source": "offline_0531",
                "status": "offline_table",
                "scraped_at": date.today().isoformat(),
                "remark": "from 面阵对比分析表0531",
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {"online_detail": 3, "online_list": 2, "offline_table": 1}
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        # normalize CoF
        key = key.replace("COF", "COF")
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        if priority.get(r.get("status") or "", 0) > priority.get(prev.get("status") or "", 0):
            # keep better status but fill gaps from prev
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
    for r in rows:
        r.pop("_detail_url", None)
    jpath = CLEAN_DIR / "cis_cameras.json"
    cpath = CLEAN_DIR / "cis_cameras.csv"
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
                "brand": "CIS",
                "count": len(rows),
                "source": "ciscorp.co.jp",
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
            write_chips(build_index(with_s), prefix="cis_sensors")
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
    ws.title = "CIS面阵"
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows)+1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 22

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "CIS Corporation — 工业面阵相机（VCC，官网）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://www.ciscorp.co.jp/en/product/camera"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(25), 10):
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

    out1 = CLEAN_DIR / "cis_cameras.xlsx"
    out2 = DESKTOP / "CIS_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "CIS_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="CIS VCC area-scan from ciscorp.co.jp")
    ap.add_argument("--include-offline", action="store_true")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--delay", type=float, default=0.25)
    args = ap.parse_args()

    rows = fetch_all(max_pages=args.max_pages, delay=args.delay)
    if args.include_offline:
        offline = load_offline(args.xlsx)
        online_keys = {re.sub(r"\s+", "", (r.get("model") or "").upper()) for r in rows}
        extra = [
            r
            for r in offline
            if re.sub(r"\s+", "", (r.get("model") or "").upper()) not in online_keys
        ]
        print(f"[offline] extra not online={len(extra)}", flush=True)
        rows.extend(extra)
    else:
        # auto-add offline only if online empty
        if len(rows) < 5:
            rows.extend(load_offline(args.xlsx))

    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "cis_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] status", Counter(r.get("status") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps') is not None)} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
