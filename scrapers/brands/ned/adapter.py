"""
NED (Nippon Electro-Sensory Devices) line-scan camera adapter.

Official: http://www.ned-sensor.com/en/line-scan-cameras/
NED is linescan-only (no area product line in catalog).

Usage:
  python -m scrapers.brands.ned.adapter
  python -m scrapers.brands.ned.adapter --from-cache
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
from xml.sax.saxutils import escape

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

BASE = "http://www.ned-sensor.com"
RAW_DIR = _ROOT / "storage" / "raw" / "ned"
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

# Curated from official product pages + dealer specs (2026-07)
# res_h: 1=single line, 2=dual, 3=trilinear
PRODUCTS: list[dict[str, Any]] = [
    # —— Ryugan mono single-line ——
    {
        "model": "RMSL2K53GE",
        "series": "Ryugan",
        "family": "2K",
        "res_w": 2048,
        "res_h": 1,
        "pixel_um": None,
        "line_rate_khz": 53.0,
        "interface": "GigE",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl2k53ge/",
        "hint": "Ryugan mono GigE",
    },
    {
        "model": "RMSL4K100CL",
        "series": "Ryugan",
        "family": "4K",
        "res_w": 4096,
        "res_h": 1,
        "line_rate_khz": 100.0,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl4k100cl/",
        "hint": "Ryugan mono CL high speed",
    },
    {
        "model": "RMSL4K100CP",
        "series": "Ryugan",
        "family": "4K",
        "res_w": 4096,
        "res_h": 1,
        "line_rate_khz": 100.0,
        "interface": "CXP",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl4k100cp/",
        "hint": "Ryugan mono CXP",
    },
    {
        "model": "RMSL4K76CP",
        "series": "Ryugan",
        "family": "4K",
        "res_w": 4096,
        "res_h": 1,
        "line_rate_khz": 76.0,
        "interface": "CXP",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl4k76cp/",
        "hint": "Ryugan mono CXP",
    },
    {
        "model": "RMSL6K17GE",
        "series": "Ryugan",
        "family": "6K",
        "res_w": 6144,
        "res_h": 1,
        "pixel_um": 7.0,
        "line_rate_khz": 17.8,
        "interface": "GigE",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl6k17ge/",
        "hint": "sensor length 43.008mm",
    },
    {
        "model": "RMSL8K100CL",
        "series": "Ryugan",
        "family": "8K",
        "res_w": 8192,
        "res_h": 1,
        "line_rate_khz": 100.0,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl8k100cl/",
        "hint": "Ryugan mono CL 2024",
    },
    {
        "model": "RMSL8K100CP",
        "series": "Ryugan",
        "family": "8K",
        "res_w": 8192,
        "res_h": 1,
        "line_rate_khz": 100.0,
        "interface": "CXP",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl8k100cp/",
        "hint": "Ryugan mono CXP high speed",
    },
    {
        "model": "RMSL16K76CP",
        "series": "Ryugan",
        "family": "16K",
        "res_w": 16384,
        "res_h": 1,
        "pixel_um": 3.5,
        "line_rate_khz": 76.923,
        "interface": "CXP",
        "color": "Mono",
        "url": f"{BASE}/en/rmsl16k76cp/",
        "hint": "16K mono 3.5um CXP",
    },
    # —— Ryugan dual mono / color ——
    {
        "model": "RMDL8K83CP",
        "series": "Ryugan",
        "family": "8K",
        "res_w": 8192,
        "res_h": 2,
        "line_rate_khz": 83.0,
        "interface": "CXP",
        "color": "Mono",
        "url": f"{BASE}/en/rmdl8k83cp/",
        "hint": "dual-line mono CXP",
    },
    {
        "model": "RCDL2K20CL",
        "series": "Ryugan",
        "family": "2K",
        "res_w": 2048,
        "res_h": 2,
        "line_rate_khz": 20.0,
        "interface": "Camera Link",
        "color": "Color",
        "url": f"{BASE}/en/rcdl2k20cl/",
        "hint": "color dual-line CL",
    },
    {
        "model": "RCDL4K8GE",
        "series": "Ryugan",
        "family": "4K",
        "res_w": 4096,
        "res_h": 2,
        "line_rate_khz": 8.4,
        "interface": "GigE",
        "color": "Color",
        "url": f"{BASE}/en/rcdl4k8ge/",
        "hint": "color dual-line GigE",
    },
    {
        "model": "RCDL8K70CP",
        "series": "Ryugan",
        "family": "8K",
        "res_w": 8192,
        "res_h": 2,
        "line_rate_khz": 70.0,
        "interface": "CXP",
        "color": "Color",
        "url": f"{BASE}/en/rcdl8k70cp/",
        "hint": "color dual-line CXP",
    },
    {
        "model": "RCDL8K83CP",
        "series": "Ryugan",
        "family": "8K",
        "res_w": 8192,
        "res_h": 2,
        "line_rate_khz": 83.0,
        "interface": "CXP",
        "color": "Color",
        "url": f"{BASE}/en/rcdl8k83cp/",
        "hint": "color dual-line CXP 2023",
    },
    # —— CLISBee-A / XCM ——
    {
        "model": "XCM1040DLCT3",
        "series": "CLISBee-A",
        "family": "1K",
        "res_w": 1024,
        "res_h": 2,
        "line_rate_khz": 35.84,
        "interface": "Camera Link",
        "color": "Color",
        "url": f"{BASE}/en/xcm1040dlct3/",
        "hint": "Bayer bilinear color",
    },
    {
        "model": "XCM2085DLCT3",
        "series": "CLISBee-A",
        "family": "2K",
        "res_w": 2048,
        "res_h": 2,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Color",
        "url": f"{BASE}/en/xcm2085dlct3/",
        "hint": "Bayer bilinear 2K color",
    },
    {
        "model": "XCM4040DLMT4",
        "series": "CLISBee-A",
        "family": "4K",
        "res_w": 4096,
        "res_h": 2,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/xcm4040dlmt4/",
        "hint": "dual-line mono 4K",
    },
    {
        "model": "XCM4085TLCT6",
        "series": "Rainbow",
        "family": "4K",
        "res_w": 4096,
        "res_h": 3,
        "pixel_um": 10.0,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Color",
        "url": f"{BASE}/en/xcm4085tlct6/",
        "hint": "RGB trilinear 10um; 85MHzx6",
    },
    {
        "model": "XCM8085DLMAT8",
        "series": "CLISBee-A",
        "family": "8K",
        "res_w": 8192,
        "res_h": 2,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/xcm8085dlmat8/",
        "hint": "dual-line mono 8K",
    },
    {
        "model": "XCM8040SAT8",
        "series": "CLISBee-A",
        "family": "8K",
        "res_w": 8192,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/xcm8040sat8/",
        "hint": "single mono 8K CL",
    },
    {
        "model": "XCM16K80SAT8",
        "series": "CLISBee-A",
        "family": "16K",
        "res_w": 16384,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/xcm16k80sat8/",
        "hint": "16K mono high res CL",
    },
    {
        "model": "NUCLi7370AT6",
        "series": "Rainbow",
        "family": "7K",
        "res_w": 7300,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Color",
        "url": f"{BASE}/en/nucli7370at6/",
        "hint": "color CCD ~7.3K cost-efficient",
    },
    # —— SU economy CCD ——
    {
        "model": "SU2020",
        "series": "SU",
        "family": "2K",
        "res_w": 2048,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/su2020/",
        "hint": "CCD economy CL",
    },
    {
        "model": "SU2025GIG",
        "series": "SU",
        "family": "2K",
        "res_w": 2048,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "GigE",
        "color": "Mono",
        "url": f"{BASE}/en/su2025gig/",
        "hint": "CCD economy GigE",
    },
    {
        "model": "SUi7440",
        "series": "SU",
        "family": "7K",
        "res_w": 7450,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/sui7440/",
        "hint": "CCD economy ~7K CL",
    },
    {
        "model": "SUi7450T2",
        "series": "SU",
        "family": "7K",
        "res_w": 7450,
        "res_h": 1,
        "line_rate_khz": None,
        "interface": "Camera Link",
        "color": "Mono",
        "url": f"{BASE}/en/sui7450t2/",
        "hint": "CCD economy CL T2",
    },
]


def http_get(url: str, tries: int = 3) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=40, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 400:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.4 + i * 0.3)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).lower().replace(" ", "")
    if "coaxpress" in s or "cxp" in s:
        return "CXP"
    if "cameralink" in s or "camera link" in str(raw).lower() or s in {"cl", "cameralink"}:
        return "Camera Link"
    if "gige" in s or "gigevision" in s:
        return "GigE"
    return str(raw)[:40]


def enrich_html(html: str, rec: dict[str, Any]) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    out = dict(rec)

    m = re.search(r"Resolution[^\d]{0,20}(\d{3,5})\s*(?:x|×)\s*(\d+)?", text, re.I)
    if m:
        out["res_w"] = int(m.group(1))
        if m.group(2):
            h = int(m.group(2))
            if h <= 8:
                out["res_h"] = h
    m2 = re.search(r"Resolution[^\d]{0,20}(\d{3,5})\s*px", text, re.I)
    if m2 and not out.get("res_w"):
        out["res_w"] = int(m2.group(1))

    m = re.search(r"Line\s*Rate[^\d]{0,15}([\d.]+)\s*kHz", text, re.I)
    if m:
        out["line_rate_khz"] = float(m.group(1))

    m = re.search(r"([\d.]+)\s*[µμu]m", text, re.I)
    if m and not out.get("pixel_um"):
        out["pixel_um"] = float(m.group(1))

    if re.search(r"CoaXPress|CXP", text, re.I) and not out.get("interface"):
        out["interface"] = "CXP"
    elif re.search(r"Camera\s*Link", text, re.I) and not out.get("interface"):
        out["interface"] = "Camera Link"
    elif re.search(r"GigE", text, re.I) and not out.get("interface"):
        out["interface"] = "GigE"

    if re.search(r"\bColor\b|colour", text, re.I) and "Mono" not in (out.get("color") or ""):
        if re.search(r"color line scan|Chroma\s*\n\s*Color", text, re.I):
            out["color"] = "Color"
    if re.search(r"Monochrome|Chroma\s*\n\s*Monochrome", text, re.I):
        out["color"] = "Mono"

    return out


def series_family(model: str, series: str | None, res_w: int | None) -> tuple[str, str]:
    s = series or "NED"
    if res_w and res_w >= 12000:
        fam = "16K"
    elif res_w and res_w >= 7000:
        fam = "8K" if res_w < 9000 else "9K"
        if 7000 <= res_w < 8000:
            fam = "7K"
        if res_w >= 8000 and res_w < 12000:
            fam = "8K"
    elif res_w and res_w >= 5000:
        fam = "6K"
    elif res_w and res_w >= 3000:
        fam = "4K"
    elif res_w and res_w >= 1500:
        fam = "2K"
    elif res_w and res_w >= 500:
        fam = "1K"
    else:
        fam = "线阵"
    # refine from model code
    m = (model or "").upper()
    mm = re.search(r"(\d+)K", m)
    if mm:
        fam = f"{mm.group(1)}K"
    return s, fam


def to_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    res_w = rec.get("res_w")
    res_h = rec.get("res_h") or 1
    series, fam = series_family(rec.get("model") or "", rec.get("series"), res_w)
    color = rec.get("color") or "Mono"
    color_zh = "彩色" if color == "Color" else "黑白"
    iface = map_interface(rec.get("interface"))
    line_rate = rec.get("line_rate_khz")

    remarks = []
    if res_h and res_h > 1:
        remarks.append(f"行数={res_h}" + (" dual" if res_h == 2 else " tri" if res_h == 3 else ""))
    if rec.get("hint"):
        remarks.append(rec["hint"])
    remarks.append("NED Japan linescan")

    if res_h and res_h > 1:
        res_text = f"{res_w}x{res_h}"
    else:
        res_text = f"{res_w} pixels" if res_w else None

    return {
        "model": rec.get("model"),
        "brand": "NED",
        "brand_en": "Nippon Electro-Sensory Devices",
        "series": series,
        "category": "线阵",
        "scan_type": "line-scan",
        "product_name": rec.get("model"),
        "family": fam,
        "sensor": None,
        "sensor_raw": None,
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": res_h if res_w else None,
        "res_text": res_text,
        "pixel_um": rec.get("pixel_um"),
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "fps_text": None,
        "max_fps": None,
        "line_rate_khz": line_rate,
        "line_rate_text": f"{line_rate}kHz" if line_rate else None,
        "interface": iface,
        "lens_mount": None,
        "qe": None,
        "read_noise": None,
        "dark_current": None,
        "url": rec.get("url") or f"{BASE}/en/line-scan-cameras/",
        "docs_url": None,
        "source": "ned-sensor.com product pages + curated catalog",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remarks),
    }


def discover(from_cache: bool = False) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages = RAW_DIR / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    products: list[dict[str, Any]] = []

    for p in PRODUCTS:
        rec = dict(p)
        slug = (p.get("url") or "").rstrip("/").split("/")[-1]
        cache = pages / f"{slug}.html" if slug else None
        if from_cache and cache and cache.exists():
            rec = enrich_html(cache.read_text(encoding="utf-8", errors="replace"), rec)
        elif not from_cache and rec.get("url"):
            print(f"[detail] {p['model']}", flush=True)
            r = http_get(rec["url"])
            if r and cache:
                cache.write_text(r.text[:600000], encoding="utf-8", errors="replace")
                rec = enrich_html(r.text, rec)
            time.sleep(0.25)
        products.append(rec)

    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = [to_row(r, scraped_at) for r in products]
    print(f"[fetch] {len(rows)} models", flush=True)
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
                for f in ("res_w", "line_rate_khz", "pixel_um", "interface", "url")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    return sorted(best.values(), key=lambda x: (x.get("series") or "", x.get("model") or ""))


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "分辨率档"),
        ("category", "分类"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直/行数"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "线频_kHz"),
        ("line_rate_text", "线频原文"),
        ("interface", "接口"),
        ("color", "颜色"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    try:
        wb = Workbook()
        ws = wb.active
        ws.title = "NED线阵"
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
        xpath = CLEAN_DIR / "ned_linescan_cameras.xlsx"
        wb.save(xpath)
        print(f"[out] {xpath}", flush=True)
        try:
            DESKTOP.mkdir(parents=True, exist_ok=True)
            desk = DESKTOP / "NED_线阵相机列表.xlsx"
            wb.save(desk)
            print(f"[out] {desk}", flush=True)
        except Exception as e:
            print(f"[warn] desktop: {e}", flush=True)
    except Exception as e:
        print(f"[warn] openpyxl: {e}; SpreadsheetML", flush=True)
        _ssml(rows, CLEAN_DIR / "ned_linescan_cameras.xlsx", cols)
        try:
            _ssml(rows, DESKTOP / "NED_线阵相机列表.xlsx", cols)
        except Exception as de:
            print(f"[warn] desktop ssml: {de}", flush=True)


def _ssml(rows: list[dict[str, Any]], path: Path, cols: list[tuple[str, str]]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '<Worksheet ss:Name="NED"><Table><Row>',
    ]
    for _, name in cols:
        lines.append(f'<Cell><Data ss:Type="String">{escape(name)}</Data></Cell>')
    lines.append("</Row>")
    for r in rows:
        lines.append("<Row>")
        for k, _ in cols:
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


def write_bundle(rows: list[dict[str, Any]]) -> None:
    rows = dedupe(rows)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    jpath = CLEAN_DIR / "ned_linescan_cameras.json"
    cpath = CLEAN_DIR / "ned_linescan_cameras.csv"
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
    write_xlsx(rows)
    print(f"[series] {dict(Counter(r.get('series') for r in rows))}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="NED Japan linescan camera catalog")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()
    rows = discover(from_cache=args.from_cache)
    write_bundle(rows)
    print(f"[done] linescan={len(rows)}", flush=True)


if __name__ == "__main__":
    main()
