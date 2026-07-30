"""
鑫图光电 Tucsen TDI / line-scan camera adapter.

Source: https://www.tucsen.net/tdi/ and product detail pages.

Does NOT overwrite area-scan tucsen_cameras.*.

Usage:
  python -m scrapers.brands.tucsen.adapter_linescan
  python -m scrapers.brands.tucsen.adapter_linescan --from-cache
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
from xml.sax.saxutils import escape

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.tucsen.adapter import map_interface, parse_specs, pick  # noqa: E402

BASE = "https://www.tucsen.net"
TDI_HUB = f"{BASE}/tdi/"
RAW_DIR = _ROOT / "storage" / "raw" / "tucsen"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

# Official TDI catalog + SKU expansion (2026-07 tucsen.net/tdi/)
# LT platform lists 3 discrete model codes on product page.
PRODUCTS: list[dict[str, Any]] = [
    {
        "model": "G8KTDILT-FAN-CXP",
        "product_name": "Gemini 8KTDI LT FAN-CXP",
        "series": "Gemini",
        "family": "TDI-8K",
        "slug": "gemini-8ktdi-lt",
        "res_w": 8208,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 500.0,
        "interface": "CXP12 x4",
        "wavelength": "300-1100nm VIS",
        "cooling": "风冷",
        "hint": "轻量版; VIS 芯片; 主动风冷",
    },
    {
        "model": "G8KTDILT-HS-CXP",
        "product_name": "Gemini 8KTDI LT HS-CXP",
        "series": "Gemini",
        "family": "TDI-8K",
        "slug": "gemini-8ktdi-lt",
        "res_w": 8208,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 500.0,
        "interface": "CXP12 x4",
        "wavelength": "300-1100nm VIS",
        "cooling": "自然散热",
        "hint": "轻量版; VIS 芯片; 被动散热",
    },
    {
        "model": "G8KTDILT-UV-HS-CXP",
        "product_name": "Gemini 8KTDI LT UV-HS-CXP",
        "series": "Gemini",
        "family": "TDI-8K",
        "slug": "gemini-8ktdi-lt",
        "res_w": 8208,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 500.0,
        "interface": "CXP12 x4",
        "wavelength": "180-1100nm UV",
        "cooling": "自然散热",
        "hint": "轻量版; UV 优势芯片 QE@266nm~65.8%",
    },
    {
        "model": "Gemini 8KTDI",
        "product_name": "Gemini 8KTDI",
        "series": "Gemini",
        "family": "TDI-8K",
        "slug": "gemini-8ktdi",
        "res_w": 8208,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 1000.0,
        "interface": "100G CoF QSFP28",
        "wavelength": "180-1100nm UV/VIS",
        "cooling": "风冷/水冷一体",
        "read_noise": None,
        "hint": "1MHz@8bit; 0℃芯片制冷; UV QE@266nm~65.8%",
    },
    {
        "model": "Gemini 16KTDI",
        "product_name": "Gemini 16KTDI",
        "series": "Gemini",
        "family": "TDI-16K",
        "slug": "gemini-16ktdi",
        "res_w": 16416,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 500.0,
        "interface": "100G CoF QSFP28",
        "wavelength": "350-1100nm",
        "cooling": "热抽排/气冷",
        "hint": "500kHz@16K; M90/M95",
    },
    {
        "model": "Dhyana 9KTDI Pro",
        "product_name": "Dhyana 9KTDI Pro",
        "series": "Dhyana",
        "family": "TDI-9K",
        "slug": "dhyana-9ktdi-pro",
        "res_w": 9072,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 600.0,
        "interface": "CoF QSFP+",
        "wavelength": "180-1100nm",
        "cooling": "风冷/水冷",
        "read_noise": 6.2,
        "hint": "600kHz@8/10bit; CoF 2x QSFP+",
    },
    {
        "model": "Dhyana 9KTDI",
        "product_name": "Dhyana 9KTDI",
        "series": "Dhyana",
        "family": "TDI-9K",
        "slug": "dhyana-9ktdi",
        "res_w": 9072,
        "tdi_stages": 256,
        "pixel_um": 5.0,
        "line_rate_khz": 510.0,
        "interface": "CXP2.0",
        "wavelength": "180-1100nm",
        "cooling": "风冷/水冷",
        "read_noise": 6.2,
        "hint": "510kHz@8bit; CXP-12 可配 1/2/4 路",
    },
]


def product_url(slug: str) -> str:
    return f"{BASE}/{slug}/"


def http_get(url: str, tries: int = 4) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 500:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.5 + i * 0.3)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def parse_line_rate(text: str) -> float | None:
    # 1 MHz / 500 KHz / 600 kHz
    m = re.search(r"([\d.]+)\s*[Mm][Hh][Zz]", text)
    if m:
        return float(m.group(1)) * 1000.0
    m = re.search(r"([\d.]+)\s*[Kk][Hh][Zz]", text)
    if m:
        return float(m.group(1))
    return None


def parse_res_stages(text: str) -> tuple[int | None, int | None]:
    # 8208 pixels x 256 stages / 9072 (H) x 256 (V)
    m = re.search(
        r"(\d{3,5})\s*(?:pixels?)?\s*[x×]\s*(\d{1,4})\s*(?:stages?|阶|级|\(?\s*V\s*\)?)?",
        text,
        re.I,
    )
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        if w >= 1024:
            return w, h
    m2 = re.search(r"(\d{3,5})\s*\(?\s*H\s*\)?\s*[x×]\s*(\d{1,4})", text, re.I)
    if m2:
        return int(m2.group(1)), int(m2.group(2))
    return None, None


def enrich_from_html(html: str, meta: dict[str, Any]) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    specs = parse_specs(soup)
    text = soup.get_text("\n", strip=True)
    rec = dict(meta)

    model_raw = pick(specs, "型号")
    if model_raw and "," not in model_raw and "，" not in model_raw and len(model_raw) < 40:
        # keep discrete SKU if meta already has one; family pages may overwrite
        if not rec.get("model") or rec["model"] in model_raw or "LT" not in rec.get("model", ""):
            if re.search(r"Gemini|Dhyana|G8K|G16K", model_raw, re.I):
                pass  # keep meta model for LT variants

    res_w, stages = parse_res_stages(
        (pick(specs, "有效像素数", "有效像素", "分辨率") or "") + "\n" + text[:3000]
    )
    if res_w:
        rec["res_w"] = res_w
    if stages and stages <= 512:
        rec["tdi_stages"] = stages

    pix = pick(specs, "像素尺寸", "像素大小")
    if pix:
        m = re.search(r"([\d.]+)", pix)
        if m:
            rec["pixel_um"] = float(m.group(1))

    lr_blob = (
        (pick(specs, "行频", "最大行频", "最大线速", "最大线速度") or "")
        + " "
        + text[:2500]
    )
    # prefer highest kHz on page for full-width mode
    rates = re.findall(r"([\d.]+)\s*[Mm][Hh][Zz]", lr_blob)
    if rates:
        rec["line_rate_khz"] = max(float(x) for x in rates) * 1000.0
    else:
        rates = re.findall(r"([\d.]+)\s*[Kk][Hh][Zz]", lr_blob)
        if rates:
            rec["line_rate_khz"] = max(float(x) for x in rates)

    iface = pick(specs, "数据接口")
    if iface:
        rec["interface"] = iface

    wl = pick(specs, "光谱范围")
    if wl:
        rec["wavelength"] = wl.replace(" ", "")

    cool = pick(specs, "制冷方式")
    if cool:
        rec["cooling"] = cool

    rn = pick(specs, "读出噪声")
    if rn:
        m = re.search(r"([\d.]+)\s*e", rn, re.I)
        if m:
            rec["read_noise"] = float(m.group(1))

    mount = pick(specs, "光学接口")
    if mount:
        rec["lens_mount"] = mount.split("，")[0].split(",")[0].strip()

    qe = pick(specs, "量子效率")
    if qe:
        rec["qe_text"] = qe[:80]

    return rec


def to_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    res_w = rec.get("res_w")
    stages = rec.get("tdi_stages") or 256
    line_rate = rec.get("line_rate_khz")
    iface = map_interface(rec.get("interface")) if rec.get("interface") else None
    if not iface and rec.get("interface"):
        iface = str(rec["interface"])[:48]

    remarks = []
    if rec.get("wavelength"):
        remarks.append(f"波长={rec['wavelength']}")
    if stages:
        remarks.append(f"TDI级数={stages}")
    if rec.get("cooling"):
        remarks.append(f"制冷={rec['cooling']}")
    if rec.get("qe_text"):
        remarks.append(f"QE={rec['qe_text']}")
    if rec.get("hint"):
        remarks.append(rec["hint"])
    remarks.append("BSI sCMOS TDI")

    fam = rec.get("family") or "TDI"
    return {
        "model": rec.get("model"),
        "brand": "Tucsen",
        "brand_en": "Tucsen / 鑫图光电",
        "series": rec.get("series"),
        "category": "线阵",
        "scan_type": "TDI",
        "product_name": rec.get("product_name") or rec.get("model"),
        "family": fam,
        "sensor": "BSI sCMOS TDI",
        "sensor_raw": "BSI sCMOS TDI",
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": stages if res_w else None,
        "res_text": f"{res_w}x{stages} TDI" if res_w else None,
        "pixel_um": rec.get("pixel_um"),
        "optical_format": None,
        "shutter": None,
        "color": "Mono",
        "color_zh": "黑白",
        "mp": None,
        "fps": None,
        "fps_text": None,
        "max_fps": None,
        "line_rate_khz": line_rate,
        "line_rate_text": f"{line_rate}kHz" if line_rate else None,
        "interface": iface,
        "lens_mount": rec.get("lens_mount"),
        "qe": None,
        "read_noise": rec.get("read_noise"),
        "dark_current": None,
        "url": rec.get("url") or product_url(rec.get("slug") or ""),
        "docs_url": None,
        "source": "tucsen.net/tdi + product specs",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remarks),
    }


def discover(from_cache: bool = False) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages = RAW_DIR / "pages_tdi"
    pages.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()

    # optional hub crawl to discover extra TDI links
    if not from_cache:
        r = http_get(TDI_HUB)
        if r:
            (RAW_DIR / "hub_tdi.html").write_text(r.text, encoding="utf-8", errors="replace")

    products: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()
    for p in PRODUCTS:
        rec = dict(p)
        rec["url"] = product_url(p["slug"])
        slug = p["slug"]
        cache_path = pages / f"{slug}.html"
        if from_cache and cache_path.exists():
            rec = enrich_from_html(
                cache_path.read_text(encoding="utf-8", errors="replace"), rec
            )
        elif not from_cache:
            # fetch once per slug
            if slug not in seen_slugs:
                print(f"[detail] {slug}", flush=True)
                r = http_get(rec["url"])
                if r:
                    cache_path.write_text(r.text[:800000], encoding="utf-8", errors="replace")
                    rec = enrich_from_html(r.text, rec)
                seen_slugs.add(slug)
                time.sleep(0.35)
            elif cache_path.exists():
                rec = enrich_from_html(
                    cache_path.read_text(encoding="utf-8", errors="replace"), rec
                )
        products.append(rec)

    (RAW_DIR / "tdi_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = [to_row(rec, scraped_at) for rec in products]
    print(f"[fetch] tdi={len(rows)}", flush=True)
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
        ("family", "产品族"),
        ("scan_type", "扫描类型"),
        ("res_w", "水平分辨率"),
        ("res_h", "TDI级数"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "线频_kHz"),
        ("line_rate_text", "线频原文"),
        ("interface", "接口"),
        ("color", "颜色"),
        ("lens_mount", "镜头接口"),
        ("read_noise", "读出噪声_e"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    try:
        wb = Workbook()
        ws = wb.active
        ws.title = "Tucsen线阵TDI"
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
        xpath = CLEAN_DIR / "tucsen_linescan_cameras.xlsx"
        wb.save(xpath)
        print(f"[out] {xpath}", flush=True)
        try:
            DESKTOP.mkdir(parents=True, exist_ok=True)
            desk = DESKTOP / "鑫图_Tucsen_线阵相机列表.xlsx"
            wb.save(desk)
            print(f"[out] {desk}", flush=True)
        except Exception as e:
            print(f"[warn] desktop: {e}", flush=True)
    except Exception as e:
        print(f"[warn] openpyxl: {e}; SpreadsheetML", flush=True)
        _ssml(rows, CLEAN_DIR / "tucsen_linescan_cameras.xlsx", cols)
        try:
            _ssml(rows, DESKTOP / "鑫图_Tucsen_线阵相机列表.xlsx", cols)
        except Exception as de:
            print(f"[warn] desktop ssml: {de}", flush=True)


def _ssml(rows: list[dict[str, Any]], path: Path, cols: list[tuple[str, str]]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '<Worksheet ss:Name="TucsenTDI"><Table><Row>',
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
    jpath = CLEAN_DIR / "tucsen_linescan_cameras.json"
    cpath = CLEAN_DIR / "tucsen_linescan_cameras.csv"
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
    ap = argparse.ArgumentParser(description="Tucsen TDI / linescan adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()
    rows = discover(from_cache=args.from_cache)
    write_bundle(rows)
    print(f"[done] linescan={len(rows)}", flush=True)


if __name__ == "__main__":
    main()
