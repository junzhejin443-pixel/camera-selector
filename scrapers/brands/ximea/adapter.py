"""
XIMEA industrial area-scan adapter.

Sources:
  - https://www.ximea.com/sitemap.xml  (product URLs)
  - Family pages with model tables (xiC, xiQ, xiX, xiB, ...)
  - Leaf product pages with Sensor/Camera properties tables

Camera Finder UI is JS-heavy; HTML family tables + detail specs are used.

Usage:
  python -m scrapers.brands.ximea.adapter
  python -m scrapers.brands.ximea.adapter --include-offline
  python -m scrapers.brands.ximea.adapter --max-pages 30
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

BASE = "https://www.ximea.com"
SITEMAP = f"{BASE}/sitemap.xml"
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "ximea"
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
    }
)

# Known industrial family landing pages (model tables)
FAMILY_URLS = [
    f"{BASE}/products/usb-vision-industrial/xic-sony-cmos-pregius-usb3-cameras",
    f"{BASE}/products/usb-vision-industrial/xiq-usb3-compact-cmos-cameras",
    f"{BASE}/products/miniature-compact/ximu-smallest-industrial-usb-cameras",
    f"{BASE}/products/embedded-system/xix-embedded-vision-multiple-cameras",
    f"{BASE}/products/embedded-system/xix-xl-large-medium-format-sony-sensor-cameras",
    f"{BASE}/products/embedded-system/xix-xtreme-high-speed-sony-pregius-s-cameras",
    f"{BASE}/products/pci-express/xib-64-high-speed-fast-industrial-cameras",
    f"{BASE}/products/pci-express/xib-high-resolution-industrial-cameras",
    f"{BASE}/products/camera-family/xic",
    f"{BASE}/products/camera-family/xiq-models",
    f"{BASE}/products/camera-family/ximu-models",
    f"{BASE}/products/camera-family/xix-models",
    f"{BASE}/products/camera-family/xix-xl",
    f"{BASE}/products/camera-family/xix-xtreme",
    f"{BASE}/products/camera-family/xib-64-models",
]

MODEL_RE = re.compile(
    r"\b((?:MQ|MC|CB|MX|MX|MU|xi)[A-Z0-9][A-Z0-9\-]{2,30})\b",
    re.I,
)

SKIP_URL_PARTS = (
    "/accessories",
    "/carrier-",
    "cbl-",
    "cable",
    "fastvideo",
    "software",
    "computer",
    "jetson",
    "photoneo",
    "x-ray",
    "xiray",
    "/guide",
)


def http_get(url: str, tries: int = 4, timeout: int = 50) -> requests.Response | None:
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
            time.sleep(0.6 + i * 0.4)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def series_from_model(model: str, url: str | None = None) -> str:
    m = (model or "").upper()
    if m.startswith("MQ"):
        return "xiQ"
    if m.startswith("MC"):
        return "xiC"
    if m.startswith("MU"):
        return "xiMU"
    if m.startswith("CB"):
        return "xiB"
    if m.startswith("MX"):
        # PCIe xiX / embedded line
        if "X8G3" in m or "X2G2" in m or "-X" in m:
            return "xiX"
        return "xiX"
    if url:
        u = url.lower()
        for fam in ("xiq", "xic", "ximu", "xix-xl", "xix-xtreme", "xix", "xib-64", "xib", "xij", "xispec"):
            if fam in u:
                return {
                    "xiq": "xiQ",
                    "xic": "xiC",
                    "ximu": "xiMU",
                    "xix-xl": "xiX-XL",
                    "xix-xtreme": "xiX-Xtreme",
                    "xix": "xiX",
                    "xib-64": "xiB-64",
                    "xib": "xiB",
                    "xij": "xiJ",
                    "xispec": "xiSpec",
                }[fam]
    return "XIMEA"


def map_interface(raw: str | None, url: str | None = None, model: str | None = None) -> str | None:
    blob = f"{raw or ''} {url or ''} {model or ''}".lower()
    if "pcie" in blob or "pci express" in blob or "pci-express" in blob:
        return "PCIe"
    if "thunderbolt" in blob:
        return "Thunderbolt"
    if "10g" in blob or "10 gbit" in blob:
        return "10GigE"
    if "gige" in blob or "gigabit" in blob:
        return "GigE"
    if "usb3" in blob or "usb 3" in blob or "usb 3.1" in blob or "usb 3.0" in blob:
        return "USB3"
    if "usb2" in blob or "usb 2" in blob:
        return "USB2"
    if "cxp" in blob or "coax" in blob:
        return "CXP"
    if "camera link" in blob:
        return "CL"
    # series defaults
    mu = (model or "").upper()
    if mu.startswith(("MQ", "MC", "MU")):
        return "USB3"
    if mu.startswith("CB") or "xib" in (url or "").lower() or "xix" in (url or "").lower():
        return "PCIe"
    return None


def map_color(sensor_type: str | None, model: str | None = None) -> tuple[str | None, str | None]:
    st = (sensor_type or "").lower()
    if "polar" in st:
        return "Polarization", "偏振"
    if "nir" in st:
        return "NIR", "NIR"
    if "swir" in st:
        return "SWIR", "SWIR"
    if "uv" in st:
        return "UV", "UV"
    if "mono" in st or "b/w" in st or "b&w" in st:
        return "Mono", "黑白"
    if "color" in st or "bayer" in st:
        return "Color", "彩色"
    m = (model or "").upper()
    # XIMEA: MG mono, CG color, RG NIR, ZG polar mono, YG polar color
    # TG = ToF, UG = UV
    if "TG-" in m or re.search(r"TG-", m):
        return "ToF", "ToF"
    if "UG-" in m or "ULTRAVIOLET" in st or "ultraviolet" in st:
        return "UV", "UV"
    if "ZG" in m or "YG" in m:
        return "Polarization", "偏振"
    if re.search(r"RG-", m) or m.endswith("RG") or "-RG" in m:
        return "NIR", "NIR"
    if re.search(r"MG-", m) or "MG-" in m or re.search(r"MG$", m):
        return "Mono", "黑白"
    if re.search(r"CG-", m) or "CG-" in m or re.search(r"CG$", m):
        return "Color", "彩色"
    if "time of flight" in st or "tof" in st:
        return "ToF", "ToF"
    n = normalize_color(sensor_type)
    if n == "Mono":
        return "Mono", "黑白"
    if n == "Color":
        return "Color", "彩色"
    return n, None


def clean_model(tok: str) -> str | None:
    t = re.sub(r"\s+", "", (tok or "").strip())
    t = t.replace("&nbsp;", "")
    # strip image/filename junk
    if not t or len(t) < 5:
        return None
    if any(x in t.lower() for x in ("camera", "black-", "dimension", "cap-", "lens-", "board-1000")):
        # allow real models only
        pass
    m = re.match(r"^((?:MQ|MC|CB|MX|MU)[A-Z0-9\-]+)$", t, re.I)
    if not m:
        return None
    model = m.group(1).upper()
    # reject cable / accessory
    if model.startswith("CBL") or model.startswith("MQ-FL"):
        return None
    # reject trailing junk suffixes that aren't variants
    if re.search(r"-(CAMERA|BLACK|DIMENSION|CAP|LENS)", model):
        return None
    return model


def extract_sensor(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    s = raw.strip().replace("\xa0", " ")
    s2 = re.sub(r"(Python|PYTHON)\s+(\d)", r"PYTHON\2", s, flags=re.I)
    s2 = re.sub(r"(IMX)\s+(\d)", r"IMX\2", s2, flags=re.I)
    s2 = re.sub(r"(GMAX)\s+(\d)", r"GMAX\2", s2, flags=re.I)
    s2 = re.sub(r"(GSPRINT|Gsprint)\s+(\d)", r"GSPRINT\2", s2, flags=re.I)
    s2 = re.sub(r"(LUX)\s+(\d)", r"LUX\2", s2, flags=re.I)
    m = re.search(
        r"(IMX[\w\-]+|PYTHON[\w\-]+|GMAX[\w\-]+|GSPRINT[\w\-]+|CMV[\w\-]+|"
        r"EV76[\w\-]+|LUX\d[\w\-]*|GSENSE[\w\-]+|XGS[\w\-]+)",
        s2,
        re.I,
    )
    if m:
        pn = m.group(1)
        if re.match(r"(?i)^gsprint", pn):
            pn = "GSPRINT" + re.sub(r"(?i)^gsprint", "", pn)
        vendor = guess_sensor_vendor(pn)
        if pn.upper().startswith("LUX"):
            vendor = "Luxima/Alexima"
        if pn.upper().startswith("PYTHON"):
            vendor = "onsemi"
        if pn.upper().startswith("EV"):
            vendor = "Teledyne e2v"
        return pn, vendor
    return s.split()[0] if s else None, guess_sensor_vendor(s)


def sitemap_product_urls(include_legacy: bool = False) -> list[str]:
    r = http_get(SITEMAP)
    if not r:
        return []
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "sitemap.xml").write_text(r.text, encoding="utf-8", errors="ignore")
    urls = re.findall(r"<loc>(https://www\.ximea\.com/products/[^<]+)</loc>", r.text)
    cleaned: list[str] = []
    for u in urls:
        u = u.strip().rstrip("/").rstrip('"').rstrip("'")
        low = u.lower()
        if any(s in low for s in SKIP_URL_PARTS):
            continue
        if not include_legacy and ("/legacy" in low or "legacy-products" in low):
            continue
        cleaned.append(u)
    # unique preserve order
    seen = set()
    out = []
    for u in cleaned:
        if u not in seen:
            seen.add(u)
            out.append(u)
    print(f"[sitemap] product urls={len(out)}", flush=True)
    return out


def parse_family_table(html: str, page_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        hdr_cells = rows[0].find_all(["th", "td"])
        hdr = [c.get_text(" ", strip=True).lower().replace("\xa0", " ") for c in hdr_cells]
        if not any("model" in h for h in hdr):
            continue
        if not any("sensor" in h or "resolution" in h for h in hdr):
            continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(hdr):
                    if n in h:
                        return i
            return None

        i_model = col("model")
        i_mp = col("resolution")  # often "2.3 MPix" first resolution col
        i_stype = col("sensor type")
        i_smodel = col("sensor model")
        i_sres = col("sensor resolution")
        i_ssize = col("sensor size")
        i_px = col("pixel size")
        i_fps = col("frame rate", "fps")
        if i_model is None:
            continue

        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True).replace("\xa0", " ") for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_model:
                continue
            model = clean_model(cells[i_model])
            if not model:
                continue
            sensor_raw = cells[i_smodel] if i_smodel is not None and i_smodel < len(cells) else None
            sensor, vendor = extract_sensor(sensor_raw)
            stype = cells[i_stype] if i_stype is not None and i_stype < len(cells) else None
            color, color_zh = map_color(stype, model)
            res_raw = cells[i_sres] if i_sres is not None and i_sres < len(cells) else None
            res_w = res_h = res_text = None
            if res_raw:
                res_w, res_h, res_text = parse_resolution_hv(
                    res_raw.replace("×", "x").replace("*", "x")
                )
            mp = parse_mp(cells[i_mp]) if i_mp is not None and i_mp < len(cells) else None
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)
            fps = parse_fps(cells[i_fps]) if i_fps is not None and i_fps < len(cells) else None
            pixel = parse_pixel_um(cells[i_px]) if i_px is not None and i_px < len(cells) else None
            optical = None
            if i_ssize is not None and i_ssize < len(cells):
                optical = map_optical(cells[i_ssize])
            iface = map_interface(None, page_url, model)
            out.append(
                make_row(
                    model=model,
                    series=series_from_model(model, page_url),
                    sensor=sensor,
                    sensor_raw=sensor_raw,
                    vendor=vendor,
                    res_w=res_w,
                    res_h=res_h,
                    res_text=res_text,
                    pixel_um=pixel,
                    optical=optical,
                    shutter="Global",  # family tables usually GS industrial
                    color=color,
                    color_zh=color_zh,
                    mp=mp,
                    fps=fps,
                    interface=iface,
                    url=page_url,
                    source="ximea.com/family",
                    status="online_family",
                )
            )
    return out


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip().replace("\xa0", " ")
    s = re.sub(r"\s+", "", s)
    if re.fullmatch(r"[\d./]+\"?", s):
        return s if s.endswith('"') else f'{s}"'
    return fix_optical_format(raw) or s


def parse_detail_page(html: str, page_url: str) -> list[dict[str, Any]]:
    """Parse leaf product page: model codes + properties tables."""
    soup = BeautifulSoup(html, "html.parser")
    # collect property maps from tables
    props: dict[str, str] = {}
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True).replace("\xa0", " ") for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2:
                k = cells[0].strip().lower()
                v = cells[1].strip()
                if k and v and k not in props:
                    props[k] = v
            elif len(cells) == 2:
                pass

    def pget(*keys: str) -> str | None:
        for k in keys:
            for pk, pv in props.items():
                if k in pk:
                    return pv
        return None

    # models: prefer title/h1 and explicit model codes near product
    models: list[str] = []
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1 = soup.find("h1")
    h1t = h1.get_text(" ", strip=True) if h1 else ""
    for blob in (title, h1t):
        for m in MODEL_RE.findall(blob):
            cm = clean_model(m)
            if cm and cm not in models:
                models.append(cm)

    # Product schema name
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(sc.string or "")
        except Exception:
            continue
        if isinstance(data, dict) and data.get("@type") == "Product":
            name = data.get("name") or data.get("sku") or ""
            for m in MODEL_RE.findall(str(name)):
                cm = clean_model(m)
                if cm and cm not in models:
                    models.append(cm)

    # body models near "Sensor model" section - take MQ/MC/CB with S7/BRD/SY suffixes
    body_models = []
    for m in MODEL_RE.findall(soup.get_text(" ", strip=True)[:8000]):
        cm = clean_model(m)
        if cm and re.search(r"-(SY|S7|ON|E2|CM|BRD|PG)", cm):
            body_models.append(cm)
    for cm in body_models:
        if cm not in models:
            models.append(cm)

    if not models:
        # last resort: any clean MQ/MC/CB in first tables area
        for m in MODEL_RE.findall(html[:50000]):
            cm = clean_model(m)
            if cm and len(cm) >= 8 and cm not in models:
                models.append(cm)
                if len(models) >= 3:
                    break

    sensor_raw = pget("sensor model")
    sensor, vendor = extract_sensor(sensor_raw)
    if not vendor and pget("sensor vendor"):
        vendor = pget("sensor vendor")
        if vendor:
            vendor = vendor.strip()
            if vendor.lower() in {"sony", "son y"}:
                vendor = "Sony"
            elif "onsemi" in vendor.lower() or "on semi" in vendor.lower():
                vendor = "onsemi"
            elif "gpixel" in vendor.lower():
                vendor = "Gpixel"
            elif "luxima" in vendor.lower() or "alexima" in vendor.lower():
                vendor = "Luxima/Alexima"
            elif "e2v" in vendor.lower():
                vendor = "Teledyne e2v"
            elif "cmosis" in vendor.lower() or "ams" in vendor.lower():
                vendor = "ams/CMOSIS"

    stype = pget("sensor type")
    res_raw = pget("sensor resolution")
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(res_raw.replace("×", "x"))
    mp = parse_mp(pget("resolution"))
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    fps = parse_fps(pget("frame rate", "fps"))
    pixel = parse_pixel_um(pget("pixel size"))
    optical = map_optical(pget("sensor size"))
    shutter = normalize_shutter(pget("shutter type"))
    iface = map_interface(pget("interface"), page_url, models[0] if models else None)

    out: list[dict[str, Any]] = []
    for model in models:
        color, color_zh = map_color(stype, model)
        out.append(
            make_row(
                model=model,
                series=series_from_model(model, page_url),
                sensor=sensor,
                sensor_raw=sensor_raw,
                vendor=vendor or guess_sensor_vendor(sensor),
                res_w=res_w,
                res_h=res_h,
                res_text=res_text,
                pixel_um=pixel,
                optical=optical,
                shutter=shutter,
                color=color,
                color_zh=color_zh,
                mp=mp,
                fps=fps,
                interface=iface or map_interface(None, page_url, model),
                url=page_url,
                source="ximea.com/detail",
                status="online_detail",
            )
        )
    return out


def make_row(
    *,
    model: str,
    series: str,
    sensor: str | None,
    sensor_raw: str | None,
    vendor: str | None,
    res_w: int | None,
    res_h: int | None,
    res_text: str | None,
    pixel_um: float | None,
    optical: str | None,
    shutter: str | None,
    color: str | None,
    color_zh: str | None,
    mp: float | None,
    fps: float | None,
    interface: str | None,
    url: str,
    source: str,
    status: str,
    remark: str | None = None,
) -> dict[str, Any]:
    return {
        "model": model,
        "brand": "XIMEA",
        "series": series,
        "category": series,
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
        "interface": interface,
        "lens_mount": None,
        "url": url,
        "docs_url": None,
        "source": source,
        "status": status,
        "scraped_at": date.today().isoformat(),
        "remark": remark,
    }


def fetch_all(
    max_pages: int | None = None,
    delay: float = 0.2,
    include_legacy: bool = False,
    skip_leaves: bool = False,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    # 1) Family pages
    fam_urls = list(FAMILY_URLS)
    for i, url in enumerate(fam_urls, 1):
        print(f"[family] {i}/{len(fam_urls)} {url.split('/')[-1]}", flush=True)
        r = http_get(url)
        if not r:
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-50:]
        (RAW_DIR / f"family_{slug}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        part = parse_family_table(r.text, url)
        print(f"  models={len(part)}", flush=True)
        rows.extend(part)
        time.sleep(delay)

    # 2) Leaf product pages from sitemap (fill gaps / more series)
    if not skip_leaves:
        all_urls = sitemap_product_urls(include_legacy=include_legacy)
        # prefer deep product pages ending with camera-ish path
        leaves = [
            u
            for u in all_urls
            if u.count("/") >= 6
            and not any(x in u.lower() for x in ("accessories", "cable", "cbl-"))
        ]
        # deprioritize pure accessories by name
        leaves = [u for u in leaves if "camera" in u.lower() or re.search(r"imx|python|cmv|gmax|lux|sensor", u, re.I)]
        if max_pages:
            leaves = leaves[:max_pages]
        print(f"[leaves] scraping {len(leaves)} product pages", flush=True)
        for i, url in enumerate(leaves, 1):
            if i % 20 == 0 or i == 1:
                print(f"[leaf] {i}/{len(leaves)}", flush=True)
            r = http_get(url)
            if not r:
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-55:]
            try:
                (RAW_DIR / f"leaf_{slug}.html").write_text(
                    r.text, encoding="utf-8", errors="ignore"
                )
            except Exception:
                pass
            part = parse_detail_page(r.text, url)
            # also try family-style tables on leaf
            if not part:
                part = parse_family_table(r.text, url)
            rows.extend(part)
            time.sleep(delay)

    print(f"[fetch] raw rows={len(rows)}", flush=True)
    return rows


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
        if not brand or "ximea" not in str(brand).lower():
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
        color_zh = {"Mono": "黑白", "Color": "彩色", "NIR": "NIR"}.get(
            color or "", str(color_raw) if color_raw else None
        )
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor else None
        sensor_pn, vendor = extract_sensor(sensor_s)
        iface_raw = str(cell(row, "接口") or "")
        out.append(
            make_row(
                model=model,
                series=series_from_model(model),
                sensor=sensor_pn or sensor_s,
                sensor_raw=sensor_s,
                vendor=vendor or guess_sensor_vendor(sensor_s),
                res_w=res_w,
                res_h=res_h,
                res_text=res_text,
                pixel_um=parse_pixel_um(cell(row, "像元大小")),
                optical=fix_optical_format(cell(row, "光学接口")),
                shutter=normalize_shutter(cell(row, "曝光模式")),
                color=color,
                color_zh=color_zh,
                mp=parse_mp(cell(row, "像素数")),
                fps=parse_fps(cell(row, "帧率")),
                interface=map_interface(iface_raw, None, model),
                url=f"{BASE}/products",
                source="offline_0531",
                status="offline_table",
                remark="from 面阵对比分析表0531",
            )
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {
        "online_family": 3,
        "online_detail": 2,
        "offline_table": 1,
    }
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        p_new = priority.get(r.get("status") or "", 0)
        p_old = priority.get(prev.get("status") or "", 0)
        if p_new > p_old:
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        elif p_new == p_old:
            # prefer more complete
            score = lambda x: sum(
                1
                for f in ("res_w", "sensor", "fps", "interface", "optical_format")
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
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "ximea_cameras.json"
    cpath = CLEAN_DIR / "ximea_cameras.csv"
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
                "brand": "XIMEA",
                "count": len(rows),
                "source": "ximea.com sitemap+family+detail",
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
            write_chips(build_index(with_s), prefix="ximea_sensors")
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
    ws.title = "XIMEA面阵"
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
    ws.column_dimensions["A"].width = 26

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "XIMEA — 工业面阵相机（官网 family 表 + 产品页）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://www.ximea.com/ (sitemap + series tables)"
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

    out1 = CLEAN_DIR / "ximea_cameras.xlsx"
    out2 = DESKTOP / "XIMEA_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "XIMEA_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="XIMEA area-scan adapter")
    ap.add_argument("--include-offline", action="store_true")
    ap.add_argument("--include-legacy", action="store_true")
    ap.add_argument("--skip-leaves", action="store_true", help="only family tables")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--delay", type=float, default=0.18)
    args = ap.parse_args()

    rows = fetch_all(
        max_pages=args.max_pages,
        delay=args.delay,
        include_legacy=args.include_legacy,
        skip_leaves=args.skip_leaves,
    )
    if args.include_offline:
        offline = load_offline(args.xlsx)
        online_keys = {re.sub(r"\s+", "", (r.get("model") or "").upper()) for r in rows}
        extra = [
            r
            for r in offline
            if re.sub(r"\s+", "", (r.get("model") or "").upper()) not in online_keys
        ]
        print(f"[offline] extra={len(extra)}", flush=True)
        rows.extend(extra)

    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "ximea_cameras.json").read_text(encoding="utf-8"))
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
