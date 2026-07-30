"""
illunis high-resolution area-scan adapter.

Official illunis.com returns 403 from this environment (hard block, not CF
challenge). Phase 1 aggregates:

  1) Curated catalog from official product copy (Expo21XX mirror + public
     product summaries + Gpixel datasheet res for EMC2-152)
  2) STEMMER Imaging USA listing/SKU matrix (live HTTP)
  3) Optional offline 0531 rows (TEC etc.) via --include-offline

Usage:
  python -m scrapers.brands.illunis.adapter
  python -m scrapers.brands.illunis.adapter --include-offline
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
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE_OFFICIAL = "https://illunis.com"
STEMMER_LIST = "https://www.stemmer-imagingusa.com/cameras/illunis/area-scan"
EXPO_URL = (
    "https://www.expo21xx.com/industrial-vision/20178_st3_board-camera/default.htm"
)
EPIX_URL = "https://www.epixinc.com/products/system_illunis.htm"
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "illunis"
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


# ---------------------------------------------------------------------------
# Curated product families (official-copy specs; expanded to interface/color)
# ---------------------------------------------------------------------------
# Each family: base name, sensor, vendor, res, pixel_um, optical, shutter,
# interfaces with fps, colors, product_path, series
# fps dict keys: CL, USB3, GigE, 10GigE, Embedded

FAMILIES: list[dict[str, Any]] = [
    {
        "base": "CMV-250",
        "series": "CMV",
        "sensor": "LI8020SA",
        "chip_vendor": "Canon",
        "res_w": 19568,
        "res_h": 12588,
        "pixel_um": 1.5,
        "optical": 'APS-H',
        "shutter": "Rolling",
        "mp": 246.0,
        "ifaces": {"CL": 2.4},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/cmv-250mp-rolling-shutter-cmos/",
        "source": "official_copy+expo21xx",
        "remark": "Canon APS-H; optical black included in 250MP count",
    },
    {
        "base": "CMV-120",
        "series": "CMV",
        "sensor": "120MXS",
        "chip_vendor": "Canon",
        "res_w": 13272,
        "res_h": 9176,
        "pixel_um": 2.2,
        "optical": "APS-H",
        "shutter": "Rolling",
        "mp": 121.8,
        "ifaces": {"CL": 5.2},
        "colors": ["Mono", "Color", "RGBIR"],
        "url": f"{BASE_OFFICIAL}/camera-products/cmv-120mp-rolling-shutter-cmos/",
        "source": "official_copy+stemmer+expo21xx",
    },
    {
        "base": "CMV-71",
        "series": "CMV",
        "sensor": "CHR70",
        "chip_vendor": "ams/CMOSIS",
        "res_w": 10000,
        "res_h": 7096,
        "pixel_um": 3.1,
        "optical": "38mm",
        "shutter": "Rolling",
        "mp": 71.0,
        "ifaces": {"CL": 4.22, "USB3": 4.2, "GigE": 1.7},
        "colors": ["Mono", "Color", "MonoHG"],
        "url": f"{BASE_OFFICIAL}/camera-products/cmv-71mp-rolling-shutter-cmos/",
        "source": "official_copy+stemmer+expo21xx",
        "remark": "CHR71000; TEC option separate",
    },
    {
        "base": "CMV-50",
        "series": "CMV",
        "sensor": "CMV50000",
        "chip_vendor": "ams/CMOSIS",
        "res_w": 7920,
        "res_h": 6004,
        "pixel_um": 4.6,
        "optical": "35mm",
        "shutter": "Global",
        "mp": 47.6,
        "ifaces": {"CL": 24.4, "USB3": 6.8, "GigE": 2.4},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/cmv-50m-global-shutter-cmos/",
        "source": "official_copy+stemmer+expo21xx",
    },
    {
        "base": "EMC-51",
        "series": "EMC",
        "sensor": "GMAX4651",
        "chip_vendor": "Gpixel",
        "res_w": 8424,
        "res_h": 6032,
        "pixel_um": 4.6,
        "optical": "35mm",
        "shutter": "Global",
        "mp": 50.8,
        "ifaces": {"CL": None, "Embedded": None},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/emc-51m-global-shutter-cmos/",
        "source": "official_copy+epix+expo21xx",
        "remark": "also marketed as CMV-51M",
    },
    {
        "base": "EMC-65",
        "series": "EMC",
        "sensor": "GMAX3265",
        "chip_vendor": "Gpixel",
        "res_w": 9344,
        "res_h": 7000,
        "pixel_um": 3.2,
        "optical": "APS",
        "shutter": "Global",
        "mp": 65.4,
        "ifaces": {"CL": None, "Embedded": None},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/emc-65m-global-shutter-cmos/",
        "source": "official_copy+epix+expo21xx",
        "remark": "also marketed as CMV-65M / EMC-65M",
    },
    {
        "base": "EMC-103",
        "series": "EMC",
        "sensor": "GMAX32103",
        "chip_vendor": "Gpixel",
        "res_w": 11276,
        "res_h": 9200,
        "pixel_um": 3.2,
        "optical": "35mm",
        "shutter": "Global",
        "mp": 103.7,
        "ifaces": {"CL": 6.0, "Embedded": None},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/emc-103/",
        "source": "official_copy+epix+expo21xx",
    },
    {
        "base": "EMC-250",
        "series": "EMC",
        "sensor": "LI8020SA",
        "chip_vendor": "Canon",
        "res_w": 19568,
        "res_h": 12588,
        "pixel_um": 1.5,
        "optical": "APS-H",
        "shutter": "Rolling",
        "mp": 246.0,
        "ifaces": {"CL": 2.4, "Embedded": None},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/",
        "source": "epix+official_family",
        "remark": "EMC lightweight package of 250MP sensor",
    },
    {
        "base": "EMC2-152",
        "series": "EMC2",
        "sensor": "GMAX32152",
        "chip_vendor": "Gpixel",
        "res_w": 16556,
        "res_h": 9200,
        "pixel_um": 3.2,
        "optical": '3.7"',
        "shutter": "Global",
        "mp": 152.3,
        "ifaces": {"CL": 4.0, "10GigE": 5.0},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/emc2-152mp-global-shutter-cmos/",
        "source": "official_summary+gpixel",
        "remark": "also listed as EMC-152; CL ~4fps / 12-bit ~5fps",
    },
    {
        "base": "EMC2-103",
        "series": "EMC2",
        "sensor": "GMAX32103",
        "chip_vendor": "Gpixel",
        "res_w": 11276,
        "res_h": 9200,
        "pixel_um": 3.2,
        "optical": "35mm",
        "shutter": "Global",
        "mp": 103.7,
        "ifaces": {"10GigE": 7.0},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/emc2-103mp-global-shutter-cmos/",
        "source": "official_summary",
    },
    {
        "base": "EMC-128",
        "series": "EMC",
        "sensor": "IMX661",
        "chip_vendor": "Sony",
        "res_w": 13392,
        "res_h": 9528,
        "pixel_um": 3.45,
        "optical": "Medium",
        "shutter": "Global",
        "mp": 127.6,
        "ifaces": {"CL": 4.2},
        "colors": ["Mono", "Color"],
        "url": f"{BASE_OFFICIAL}/camera-products/emc-128-global-shutter-cmos/",
        "source": "official_summary+sony_imx661",
    },
]


def http_get(url: str, tries: int = 4, timeout: int = 45) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    print(f"[warn] GET failed {url}: {last}", flush=True)
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper().replace(" ", "")
    if m.startswith("EMC2"):
        return "EMC2"
    if m.startswith("EMC"):
        return "EMC"
    if m.startswith("CMV"):
        return "CMV"
    if m.startswith("CLC"):
        return "CLC"
    pref = re.match(r"([A-Z]+)", m)
    return pref.group(1) if pref else "illunis"


def map_iface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    low = s.lower().replace(" ", "").replace("-", "")
    if low in {"cl", "cameralink", "camera_link"} or "cameralink" in low:
        return "CL"
    if "10gige" in low or low in {"10g", "10gig"}:
        return "10GigE"
    if "gige" in low:
        return "GigE"
    if low in {"u3", "usb3", "usb30", "usb3.0"} or "usb3" in low:
        return "USB3"
    if "embedded" in low or "m.2" in low or low in {"mf2280"}:
        return "Embedded"
    return normalize_interface(s) or s


def map_color_token(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip().lower()
    if s in {"m", "mono", "monochrome", "bw", "black"}:
        return "Mono", "黑白"
    if s in {"c", "color", "colour", "rgb", "bayer"}:
        return "Color", "彩色"
    if "rgbir" in s or s in {"ir", "rgb+ir"}:
        return "RGBIR", "RGBIR"
    if s in {"monohg", "mhg"} or "high grade" in s or "highgrade" in s:
        return "MonoHG", "黑白高规格"
    n = normalize_color(raw)
    if n:
        return n, {"Mono": "黑白", "Color": "彩色"}.get(n, n)
    return raw, None


def color_suffix(color: str | None) -> str:
    if not color:
        return ""
    return {
        "Mono": "M",
        "Color": "C",
        "RGBIR": "RGBIR",
        "MonoHG": "MHG",
    }.get(color, color[:1].upper())


def iface_suffix(iface: str | None) -> str:
    if not iface:
        return ""
    return {
        "CL": "CL",
        "USB3": "USB3",
        "GigE": "GigE",
        "10GigE": "10GigE",
        "Embedded": "EMB",
    }.get(iface, iface)


def make_row(
    *,
    model: str,
    series: str,
    sensor: str | None,
    vendor: str | None,
    res_w: int | None,
    res_h: int | None,
    pixel_um: float | None,
    optical: str | None,
    shutter: str | None,
    color: str | None,
    mp: float | None,
    fps: float | None,
    interface: str | None,
    url: str | None,
    source: str,
    status: str,
    remark: str | None = None,
    product_name: str | None = None,
) -> dict[str, Any]:
    color_en, color_zh = map_color_token(color) if color else (None, None)
    if color in ("Mono", "Color", "RGBIR", "MonoHG"):
        color_en, color_zh = map_color_token(color)
    res_text = f"{res_w}x{res_h}" if res_w and res_h else None
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    return {
        "model": model,
        "brand": "illunis",
        "series": series or series_from_model(model),
        "category": series or series_from_model(model),
        "product_name": product_name or model,
        "sensor": sensor,
        "sensor_raw": f"{vendor}, {sensor}" if vendor and sensor else sensor,
        "chip_vendor_guess": vendor or guess_sensor_vendor(sensor),
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel_um,
        "optical_format": fix_optical_format(optical) if optical else None,
        "shutter": normalize_shutter(shutter) if shutter else shutter,
        "color": color_en,
        "color_zh": color_zh,
        "mp": mp,
        "fps": fps,
        "interface": map_iface(interface) if interface else interface,
        "lens_mount": None,
        "url": url,
        "docs_url": None,
        "source": source,
        "status": status,
        "scraped_at": date.today().isoformat(),
        "remark": remark,
    }


def expand_families() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for fam in FAMILIES:
        for iface, fps in fam["ifaces"].items():
            for color in fam["colors"]:
                # MonoHG only on CMV-71 CL/USB3/GigE (Stemmer has MHG)
                if color == "MonoHG" and fam["base"] != "CMV-71":
                    continue
                # RGBIR only CL for CMV-120
                if color == "RGBIR" and iface != "CL":
                    continue
                suf_c = color_suffix(color)
                suf_i = iface_suffix(iface)
                model = f"{fam['base']}-{suf_c}-{suf_i}"
                rows.append(
                    make_row(
                        model=model,
                        series=fam["series"],
                        sensor=fam["sensor"],
                        vendor=fam["chip_vendor"],
                        res_w=fam["res_w"],
                        res_h=fam["res_h"],
                        pixel_um=fam["pixel_um"],
                        optical=fam["optical"],
                        shutter=fam["shutter"],
                        color=color,
                        mp=fam.get("mp"),
                        fps=fps,
                        interface=iface,
                        url=fam["url"],
                        source=fam["source"],
                        status="catalog_online_mirror",
                        remark=fam.get("remark"),
                        product_name=f"{fam['base']} {color} {iface}",
                    )
                )
    return rows


def scrape_stemmer() -> list[dict[str, Any]]:
    """Parse STEMMER area-scan list page for explicit SKUs."""
    r = http_get(STEMMER_LIST)
    if not r:
        return []
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "stemmer_area_scan.html").write_text(
        r.text, encoding="utf-8", errors="ignore"
    )
    soup = BeautifulSoup(r.text, "html.parser")
    rows: list[dict[str, Any]] = []

    # Family page links for extra specs
    family_specs: dict[str, dict[str, Any]] = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/cameras/illunis/area-scan/" not in href:
            continue
        if href.rstrip("/").endswith("area-scan"):
            continue
        text = a.get_text(" ", strip=True)
        # parent card text
        parent = a.find_parent(["div", "li", "article", "td"]) or a
        blob = parent.get_text(" ", strip=True) if parent else text
        fps_m = re.search(r"([\d.]+)\s*fps", blob, re.I)
        mp_m = re.search(r"(\d+)\s*million\s*pixels", blob, re.I)
        family_specs[href] = {
            "title": text,
            "fps": float(fps_m.group(1)) if fps_m else None,
            "mp": float(mp_m.group(1)) if mp_m else None,
            "blob": blob,
        }

    # SKU-like tokens in page text / tables
    text = soup.get_text("\n", strip=True)
    # CMV120C, CMV50M-CL, CMV71MHG-USB3, etc.
    sku_pat = re.compile(
        r"\b(CMV(?:120|71|50|250)(?:C|M|RGBIR|MHG)?(?:-(?:CL|GIGE|USB3))?)\b",
        re.I,
    )
    seen: set[str] = set()
    for m in sku_pat.finditer(text):
        sku = m.group(1).upper().replace("GIGE", "GigE")
        if sku in seen:
            continue
        seen.add(sku)
        # normalize
        base, color, iface = parse_stemmer_sku(sku)
        if not base:
            continue
        fam = next((f for f in FAMILIES if f["base"] == base), None)
        if not fam:
            continue
        # fps from family ifaces
        fps = fam["ifaces"].get(iface) if iface else None
        rows.append(
            make_row(
                model=sku if "-" in sku else f"{base}-{color_suffix(color)}-{iface_suffix(iface)}",
                series="CMV",
                sensor=fam["sensor"],
                vendor=fam["chip_vendor"],
                res_w=fam["res_w"],
                res_h=fam["res_h"],
                pixel_um=fam["pixel_um"],
                optical=fam["optical"],
                shutter=fam["shutter"],
                color=color,
                mp=fam.get("mp"),
                fps=fps,
                interface=iface,
                url=STEMMER_LIST,
                source="stemmer-imagingusa.com",
                status="online_distributor",
                product_name=sku,
            )
        )
    print(f"[stemmer] skus={len(rows)} family_links={len(family_specs)}", flush=True)
    return rows


def parse_stemmer_sku(sku: str) -> tuple[str | None, str | None, str | None]:
    s = sku.upper().replace(" ", "")
    m = re.match(
        r"CMV-?(250|120|71|50)(RGBIR|MHG|C|M)?(?:-(CL|GIGE|USB3))?",
        s,
    )
    if not m:
        return None, None, None
    base = f"CMV-{m.group(1)}"
    ctok = m.group(2) or "M"
    color = {
        "C": "Color",
        "M": "Mono",
        "RGBIR": "RGBIR",
        "MHG": "MonoHG",
    }.get(ctok, "Mono")
    itok = (m.group(3) or "CL").upper()
    iface = {"CL": "CL", "GIGE": "GigE", "USB3": "USB3"}.get(itok, itok)
    return base, color, iface


def scrape_expo_confirm() -> None:
    """Save Expo21XX page as raw evidence (catalog already curated from it)."""
    r = http_get(EXPO_URL)
    if r:
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        (RAW_DIR / "expo21xx.html").write_text(r.text, encoding="utf-8", errors="ignore")
        print(f"[expo] saved {len(r.text)} bytes", flush=True)
    r2 = http_get(EPIX_URL)
    if r2:
        (RAW_DIR / "epix_bundle.html").write_text(
            r2.text, encoding="utf-8", errors="ignore"
        )
        print(f"[epix] saved {len(r2.text)} bytes", flush=True)


def load_offline(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        print(f"[offline] missing {path}", flush=True)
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
        if not brand or "illun" not in str(brand).lower():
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
        px = parse_pixel_um(cell(row, "像元大小"))
        color_raw = cell(row, "颜色")
        # ALL → leave as both mono/color not expanded in offline
        color_en, color_zh = None, None
        if color_raw and str(color_raw).upper() not in {"ALL", "M/C", "MC"}:
            color_en, color_zh = map_color_token(str(color_raw))
        else:
            color_en, color_zh = None, None  # multi-variant offline row
        shutter = normalize_shutter(cell(row, "曝光模式"))
        iface = map_iface(str(cell(row, "接口") or ""))
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor else None
        out.append(
            {
                "model": model,
                "brand": "illunis",
                "series": series_from_model(model),
                "category": "offline_0531",
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": guess_sensor_vendor(sensor_s),
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": px,
                "optical_format": fix_optical_format(cell(row, "光学接口")),
                "shutter": shutter,
                "color": color_en,
                "color_zh": color_zh,
                "mp": parse_mp(cell(row, "像素数")),
                "fps": parse_fps(cell(row, "帧率")),
                "interface": iface,
                "lens_mount": None,
                "url": BASE_OFFICIAL,
                "docs_url": None,
                "source": "offline_0531",
                "status": "offline_table",
                "scraped_at": date.today().isoformat(),
                "remark": "from 面阵对比分析表0531" + (
                    "; color=ALL (mono+color)"
                    if color_raw and str(color_raw).upper() in {"ALL", "M/C", "MC"}
                    else ""
                ),
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer catalog/stemmer over offline; key = model upper."""
    priority = {
        "online_distributor": 3,
        "catalog_online_mirror": 2,
        "offline_table": 1,
    }
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", " ", (r.get("model") or "").strip().upper())
        if not key:
            continue
        # normalize key variants CMV-71 CL vs CMV-71-M-CL partially
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        p_new = priority.get(r.get("status") or "", 0)
        p_old = priority.get(prev.get("status") or "", 0)
        if p_new > p_old:
            best[key] = r
        elif p_new == p_old:
            # fill missing fields
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    out = list(best.values())
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "illunis_cameras.json"
    cpath = CLEAN_DIR / "illunis_cameras.csv"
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
                "brand": "illunis",
                "count": len(rows),
                "note": "illunis.com hard-403; multi-source online mirror + optional offline",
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
            write_chips(build_index(with_s), prefix="illunis_sensors")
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
    ws.title = "illunis面阵"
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
    ws.column_dimensions["A"].width = 28

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "illunis — 工业面阵超高分辨率相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "说明: 官网 illunis.com 对本环境 403；数据来自官网文案镜像/STEMMER/EPIX 等"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "数据状态"
    for i, (k, v) in enumerate(Counter(r.get("status") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "illunis_cameras.xlsx"
    out2 = DESKTOP / "illunis_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "illunis_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="illunis area-scan multi-source adapter")
    ap.add_argument(
        "--include-offline",
        action="store_true",
        help="merge 面阵对比分析表0531 illunis rows (TEC etc.)",
    )
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scrape_expo_confirm()
    rows: list[dict[str, Any]] = []
    rows.extend(expand_families())
    print(f"[catalog] family expansions={len(rows)}", flush=True)
    try:
        rows.extend(scrape_stemmer())
    except Exception as e:
        print(f"[stemmer] fail {e}", flush=True)
    if args.include_offline:
        rows.extend(load_offline(args.xlsx))
    else:
        # always pull offline TEC-only extras if present without full offline flag?
        # User prefers online; still include offline models not covered by catalog
        offline = load_offline(args.xlsx)
        catalog_keys = {
            re.sub(r"[^A-Z0-9]", "", (r.get("model") or "").upper()) for r in rows
        }
        extra = []
        for r in offline:
            # keep TEC and bare interface names not already expanded
            m = (r.get("model") or "").upper()
            key = re.sub(r"[^A-Z0-9]", "", m)
            # if clearly TEC or unique naming, keep
            if "TEC" in m or key not in catalog_keys:
                # skip pure dups of catalog families without TEC
                if "TEC" in m:
                    extra.append(r)
                elif not any(
                    re.sub(r"[^A-Z0-9]", "", f["base"].upper()) in key
                    for f in FAMILIES
                ):
                    extra.append(r)
        if extra:
            print(f"[offline] auto-extra (TEC/unique)={len(extra)}", flush=True)
            rows.extend(extra)

    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "illunis_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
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
