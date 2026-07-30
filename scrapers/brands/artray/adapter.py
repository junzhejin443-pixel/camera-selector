"""
ARTRAY Co., Ltd. area-scan camera adapter (EN site).

Source: https://artray.co.jp/en/products/*.html specification tables.

Usage:
  python -m scrapers.brands.artray.adapter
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

BASE = "https://artray.co.jp"
PRODUCTS_URL = f"{BASE}/en/products/"
RAW_DIR = _ROOT / "storage" / "raw" / "artray"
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

SKIP_PAGES = re.compile(
    r"SDK\.html|option-soft|soft-dev|line-tnir|l1024tnir",
    re.I,
)
SKIP_MODEL = re.compile(r"^ARTCAM-L\d|LINE\s*SCAN|linescan", re.I)


def http_get(url: str, tries: int = 4, timeout: int = 50) -> requests.Response:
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
    raise RuntimeError(f"GET failed {url}: {last}")


def discover_series_pages() -> list[str]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    r = http_get(PRODUCTS_URL)
    (RAW_DIR / "en_products.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    pages: set[str] = set()
    for a in soup.find_all("a", href=True):
        full = urljoin(r.url, a["href"]).split("#")[0].split("?")[0]
        if re.search(r"/en/products/[^/]+\.html$", full) and not SKIP_PAGES.search(full):
            pages.add(full)
    # always include known series that may only appear under tags
    for slug in [
        "imx-ubs3-t2",
        "imx-wom",
        "mi-usb3-t2",
        "mi-wom",
        "scmos",
        "rgb-ir",
        "hi-res",
        "uvc",
        "1000mini",
        "022mini",
        "0134ar-wom",
        "130hp-wom",
        "130swir",
        "99xswir-series",
        "2350swir",
        "tnir",
        "mwir",
        "487uv",
        "407uv",
        "2020uv",
        "9701uv",
        "hd3",
        "nir-cmos-t2",
        "nir-wom",
        "soft-X-rays",
        "thermo",
    ]:
        pages.add(f"{BASE}/en/products/{slug}.html")
    out = sorted(p for p in pages if not SKIP_PAGES.search(p))
    (RAW_DIR / "series_pages.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[discover] {len(out)} series pages", flush=True)
    return out


def norm_header(h: str) -> str:
    h = re.sub(r"\s+", " ", (h or "").replace("\xa0", " ")).strip().lower()
    h = h.replace("(h)×(v)", "hxv").replace("(h)x(v)", "hxv")
    return h


def col_map(headers: list[str]) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, h in enumerate(headers):
        nh = norm_header(h)
        if "model" in nh and "sensor" not in nh:
            idx.setdefault("model", i)
        elif nh in {"type", "color / monochrome"} or nh == "type":
            idx.setdefault("type", i)
        elif "interface" in nh and "lens" not in nh:
            idx.setdefault("interface", i)
        elif "pixel" in nh and ("approx" in nh or nh.startswith("pixels")):
            idx.setdefault("mp", i)
        elif "sensor manufacturer" in nh or nh == "sensor manufacturer":
            idx.setdefault("sensor_mfr", i)
        elif nh == "sensor" or "sensor type" in nh or ("sensor" in nh and "manuf" not in nh and "chart" not in nh):
            idx.setdefault("sensor", i)
        elif "shutter" in nh:
            idx.setdefault("shutter", i)
        elif "optical size" in nh or nh == "optical size":
            idx.setdefault("optical", i)
        elif "output resolution" in nh or "resolution (h)" in nh or nh == "output resolution":
            idx.setdefault("res", i)
        elif "pixel size" in nh:
            idx.setdefault("pixel", i)
        elif "frame rate" in nh or nh == "frame rate":
            idx.setdefault("fps", i)
        elif "spectral" in nh or "detection wavelength" in nh or "wavelength" in nh:
            idx.setdefault("spectrum", i)
        elif "effective" in nh and ("image" in nh or "imaging" in nh):
            idx.setdefault("image_size", i)
    return idx


def cell(cells: list[str], idx: dict[str, int], key: str) -> str | None:
    i = idx.get(key)
    if i is None or i >= len(cells):
        return None
    v = cells[i].strip()
    if not v or v.lower() in {"-", "—", "n/a", "click here", "here"}:
        return None
    return v


def is_line_scan(model: str, page_url: str) -> bool:
    if SKIP_MODEL.search(model or ""):
        return True
    if re.search(r"line-tnir|l1024tnir|linescan|line-scan", page_url, re.I):
        return True
    if re.search(r"-L\d{3,}", model or "", re.I):
        return True
    return False


def series_from_model(model: str, page_slug: str) -> str:
    m = (model or "").upper()
    if "SWIR" in m or "TNIR" in m:
        return "SWIR/TNIR"
    if "MWIR" in m:
        return "MWIR"
    if "UV" in m:
        return "UV"
    if "RGBIR" in m or "RGB-IR" in m:
        return "RGB-IR"
    if "IMX" in m:
        return "IMX"
    if re.search(r"-MI|-AR", m) or "MI-" in page_slug.upper():
        return "MI"
    if "SCMOS" in page_slug.upper() or "3030" in m or "7050" in m or "9701" in m:
        if "UV" not in m:
            return "sCMOS"
    if "MINI" in m or "mini" in page_slug:
        return "Mini"
    if "UVC" in m or "uvc" in page_slug:
        return "UVC"
    if "HD3" in m:
        return "HD-SDI"
    if "XQE" in m or "X-RAY" in page_slug.upper() or "SOFT-X" in page_slug.upper():
        return "X-ray"
    if m.startswith("HM-") or "thermo" in page_slug:
        return "LWIR"
    # ARTCAM-xxx
    pref = re.match(r"(ARTCAM-[A-Z0-9]+)", m)
    if pref:
        return pref.group(1)[:20]
    return page_slug or "ARTRAY"


def map_interface(raw: str | None, model: str) -> str | None:
    blob = f"{raw or ''} {model or ''}".upper().replace(" ", "")
    # reject dimension-like "interface" values from misaligned tables
    if raw and re.search(r"\d+\s*[×x]\s*\d+\s*[×x]\s*\d+", raw):
        raw = None
        blob = (model or "").upper().replace(" ", "")
    if "CAMERALINK" in blob or re.search(r"(?<![A-Z])CL(?![A-Z0-9])", blob) or blob.endswith("-CL") or "-CL" in blob:
        return "CL"
    if "10GIGE" in blob or "10G" in blob:
        return "10GigE"
    if "GIGE" in blob or "ETHERNET" in blob or "RJ45" in blob:
        return "GigE"
    if "USB3" in blob or "USB3.0" in blob or "USB 3" in (raw or "").upper():
        return "USB3"
    if "USB2" in blob or "WOM" in blob or "USB2.0" in blob:
        return "USB2"
    if "UVC" in blob:
        return "UVC"
    if "HD-SDI" in blob or "HDSDI" in blob or "HD3" in blob:
        return "HD-SDI"
    if "HDMI" in blob:
        return "HDMI"
    if raw and len(raw) < 24 and not re.search(r"\d+[×x]\d+", raw):
        return raw.strip()[:40]
    return None


def map_color(type_raw: str | None, model: str, spectrum: str | None) -> tuple[str | None, str | None]:
    blob = f"{type_raw or ''} {model or ''} {spectrum or ''}".upper()
    if "SWIR" in blob or "TNIR" in blob or "INGAAS" in blob or "1700" in blob:
        return "SWIR", "SWIR"
    if "MWIR" in blob:
        return "MWIR", "MWIR"
    if "LWIR" in blob or "THERMO" in blob or model.upper().startswith("HM-"):
        return "LWIR", "LWIR"
    if "UV" in blob or "ULTRAVIOLET" in blob:
        return "UV", "UV"
    if "RGB-IR" in blob or "RGBIR" in blob:
        return "RGB-IR", "RGB-IR"
    if "MONO" in blob and "COLOR" in blob:
        return "Mono/Color", "黑白/彩色"
    if "MONO" in blob or "MONOCHROME" in blob:
        return "Mono", "黑白"
    if "COLOR" in blob or "COLOUR" in blob:
        return "Color", "彩色"
    return None, None


def map_sensor(
    sensor_raw: str | None, sensor_mfr: str | None, model: str
) -> tuple[str | None, str | None, str | None]:
    """Return sensor PN, vendor guess, raw string."""
    raw_parts = [p for p in (sensor_raw, sensor_mfr) if p]
    raw = " / ".join(raw_parts) if raw_parts else None
    pn = None
    blob = f"{sensor_raw or ''} {model or ''}"
    # Real chip PNs only (IMX must be followed by digits — not IMX-USB3 interface suffix)
    m = re.search(
        r"(IMX\d{3,}[A-Z0-9-]*|AR0\d{2,}[A-Z0-9]*|AR1\d{2,}[A-Z0-9]*|MT9[\w-]+|"
        r"CMV\d+[\w-]*|GMAX\d+[\w-]*|GSENSE\d+[A-Z0-9-]*|LI\d{3,}[A-Z0-9]*|"
        r"PYTHON\d+[\w-]*|EV\d{2,}[\w-]*|Cardinal\d+|GSPRINT\d+[\w-]*)",
        blob,
        re.I,
    )
    if m:
        pn = m.group(1)
        # strip trailing interface suffixes accidentally glued
        pn = re.sub(r"-(?:USB3|USB2|WOM|CL|T2|TEC|HD3).*$", "", pn, flags=re.I)
    # model embeds: ARTCAM-264IMX-WOM / ARTCAM-174IMX-USB3-T2 → prefer digits before IMX
    if not pn:
        m2 = re.search(r"(\d{3,4})IMX", model or "", re.I)
        if m2:
            pn = f"IMX{m2.group(1)}"
        else:
            m2b = re.search(r"IMX(\d{3,4})", model or "", re.I)
            if m2b:
                pn = f"IMX{m2b.group(1)}"
    # model embeds Aptina/onsemi: ARTCAM-0134AR-WOM
    if not pn:
        m3 = re.search(r"(\d{3,4})AR(?:-|$)", model or "", re.I)
        if m3:
            pn = f"AR{m3.group(1)}"
    vendor = None
    if sensor_mfr:
        sm = sensor_mfr.lower()
        if "sony" in sm:
            vendor = "Sony"
        elif "onsemi" in sm or "on semiconductor" in sm or "aptina" in sm:
            vendor = "onsemi"
        elif "gpixel" in sm:
            vendor = "Gpixel"
        elif "canon" in sm:
            vendor = "Canon"
        elif "hamamatsu" in sm:
            vendor = "Hamamatsu"
        elif "scd" in sm:
            vendor = "SCD"
        elif "sumitomo" in sm:
            vendor = "Sumitomo"
        elif "xenics" in sm:
            vendor = "Xenics"
        elif "i3" in sm:
            vendor = "i3system"
    if not vendor and pn:
        vendor = guess_sensor_vendor(pn)
    return pn, vendor, raw


def category_from_page(slug: str, model: str, spectrum: str | None) -> str:
    blob = f"{slug} {model} {spectrum or ''}".lower()
    if "swir" in blob or "tnir" in blob:
        return "SWIR"
    if "mwir" in blob:
        return "MWIR"
    if "thermo" in blob or "lwir" in blob or model.upper().startswith("HM-"):
        return "LWIR"
    if "uv" in blob and "uvc" not in blob:
        return "UV"
    if "rgb-ir" in blob or "rgbir" in blob:
        return "RGB-IR"
    if "nir" in blob:
        return "NIR"
    if "x-ray" in blob or "xray" in blob or "soft-x" in blob:
        return "X-ray"
    if "hd3" in blob or "hd-sdi" in blob:
        return "Monitor"
    if "hi-res" in blob or "250" in blob:
        return "High-res"
    if "scmos" in blob:
        return "sCMOS"
    if "usb3" in blob or "usb2" in blob or "wom" in blob or "uvc" in blob or "mini" in blob:
        return "Visible"
    return "Area"


def parse_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip().replace("‐", "-").replace("–", "-")
    # 2/3-inch, 1/1.8-inch, 35mm Full Frame
    s = re.sub(r"\s+", " ", s)
    return s[:48]


def parse_table_rows(html: str, page_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    slug = page_url.rstrip("/").split("/")[-1].replace(".html", "")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
        if not any("model" in h.lower() for h in headers):
            continue
        idx = col_map(headers)
        if "model" not in idx:
            continue
        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= idx["model"]:
                continue
            model = cell(cells, idx, "model")
            if not model or not re.search(r"ARTCAM|HM-", model, re.I):
                continue
            # strip trailing junk
            model = re.split(r"\s{2,}|Click", model)[0].strip()
            if is_line_scan(model, page_url):
                continue

            type_raw = cell(cells, idx, "type")
            iface_raw = cell(cells, idx, "interface")
            res_raw = cell(cells, idx, "res")
            # HD 1080p special
            res_w = res_h = res_text = None
            if res_raw:
                if re.search(r"1080p|1920\s*[x×]\s*1080", res_raw, re.I):
                    res_w, res_h, res_text = 1920, 1080, "1920x1080"
                else:
                    res_w, res_h, res_text = parse_resolution_hv(
                        res_raw.replace("×", "x").replace("*", "x")
                    )
            mp = parse_mp(cell(cells, idx, "mp"))
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)
            fps = parse_fps(cell(cells, idx, "fps"))
            pixel_raw = cell(cells, idx, "pixel")
            pixel_um = None
            if pixel_raw:
                m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", pixel_raw)
                if m:
                    try:
                        pixel_um = float(m.group(1))
                    except ValueError:
                        pixel_um = parse_pixel_um(pixel_raw)
                else:
                    pixel_um = parse_pixel_um(pixel_raw)
            shutter = normalize_shutter(cell(cells, idx, "shutter"))
            spectrum = cell(cells, idx, "spectrum")
            sensor_pn, vendor, sensor_raw = map_sensor(
                cell(cells, idx, "sensor"), cell(cells, idx, "sensor_mfr"), model
            )
            color, color_zh = map_color(type_raw, model, spectrum)
            interface = map_interface(iface_raw, model)
            # WOM implies USB2 if no interface col
            if not interface and "WOM" in model.upper():
                interface = "USB2"
            if not interface and "USB3" in model.upper():
                interface = "USB3"
            if not interface and "UVC" in model.upper():
                interface = "UVC"

            remark_parts = []
            if type_raw:
                remark_parts.append(type_raw)
            if spectrum:
                remark_parts.append(f"λ={spectrum}")
            img_sz = cell(cells, idx, "image_size")
            if img_sz:
                remark_parts.append(f"active={img_sz}")

            out.append(
                {
                    "model": model,
                    "brand": "ARTRAY",
                    "brand_en": "ARTRAY",
                    "series": series_from_model(model, slug),
                    "category": category_from_page(slug, model, spectrum),
                    "product_name": model,
                    "sensor": sensor_pn,
                    "sensor_raw": sensor_raw,
                    "chip_vendor_guess": vendor,
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel_um,
                    "optical_format": parse_optical(cell(cells, idx, "optical")),
                    "shutter": shutter,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": fps,
                    "interface": interface,
                    "lens_mount": None,
                    "url": page_url,
                    "docs_url": None,
                    "source": f"artray.co.jp/en/products/{slug}.html",
                    "status": "online",
                    "scraped_at": date.today().isoformat(),
                    "remark": "; ".join(remark_parts) if remark_parts else None,
                    "page_slug": slug,
                }
            )
    return out


def fetch_all(*, use_cache: bool = True) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages = discover_series_pages()
    rows: list[dict[str, Any]] = []
    for i, url in enumerate(pages, 1):
        print(f"[{i}/{len(pages)}] {url}", flush=True)
        slug = url.rstrip("/").split("/")[-1]
        cache = RAW_DIR / f"series_{slug}"
        html: str | None = None
        if use_cache and cache.exists() and cache.stat().st_size > 3000:
            html = cache.read_text(encoding="utf-8", errors="replace")
            print("  (cache)", flush=True)
        else:
            try:
                r = http_get(url)
            except Exception as e:
                print(f"  fail {e}", flush=True)
                continue
            html = r.text
            cache.write_text(html, encoding="utf-8", errors="replace")
            time.sleep(0.25)
        part = parse_table_rows(html, url)
        print(f"  rows={len(part)}", flush=True)
        rows.extend(part)
    return rows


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
        # prefer row with more filled fields
        score = lambda x: sum(
            1
            for k in ("res_w", "fps", "sensor", "interface", "pixel_um", "shutter")
            if x.get(k)
        )
        if score(r) > score(prev):
            best[key] = r
    out = list(best.values())
    out.sort(key=lambda x: (x.get("category") or "", x.get("model") or ""))
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "artray_cameras.json"
    cpath = CLEAN_DIR / "artray_cameras.csv"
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
                "brand": "ARTRAY",
                "count": len(rows),
                "source": "artray.co.jp EN product tables",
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
            write_chips(build_index(with_s), prefix="artray_sensors")
        else:
            print("[chip] no PN sensors", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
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
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "ARTRAY面阵"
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
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["S"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "ARTRAY — 面阵/特种相机（已排除线扫与软件页）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: artray.co.jp/en/products/*.html tables"
    ws2["A9"] = "分类分布"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 10):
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

    out1 = CLEAN_DIR / "artray_cameras.xlsx"
    out2 = DESKTOP / "ARTRAY_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "ARTRAY_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="ARTRAY area-scan from EN product tables")
    ap.add_argument(
        "--from-cache",
        action="store_true",
        help="Prefer raw series_*.html cache (default behavior is already cache-first)",
    )
    ap.add_argument(
        "--no-cache",
        action="store_true",
        help="Force re-download all series pages",
    )
    args = ap.parse_args()
    use_cache = not args.no_cache
    rows = fetch_all(use_cache=use_cache)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "artray_cameras.json").read_text(encoding="utf-8"))
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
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
