"""
Crevis (Korea) industrial camera adapter.

Source: https://www.crevis.co.kr/ Product list + productView tables.
Requires Playwright (site returns empty shell to simple requests).

Usage:
  python -m scrapers.brands.crevis.adapter
  python -m scrapers.brands.crevis.adapter --from-cache
  python -m scrapers.brands.crevis.adapter --linescan-only
  python -m scrapers.brands.crevis.adapter --no-detail   # list card text only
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

from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from playwright.sync_api import sync_playwright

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

BASE = "https://www.crevis.co.kr"

# Vision camera list pages (depth1=2)
LIST_PAGES = [
    {"id": "gige", "url": f"{BASE}/Product/productListD3?depth2=10&depth3=12&page_size=60", "family": "Standard", "scan": "area"},
    {"id": "usb3", "url": f"{BASE}/Product/productListD3?depth2=10&depth3=13&page_size=60", "family": "Standard", "scan": "area"},
    {"id": "cl", "url": f"{BASE}/Product/productListD3?depth2=10&depth3=33&page_size=60", "family": "Standard", "scan": "area"},
    {"id": "cxp", "url": f"{BASE}/Product/productListD3?depth2=10&depth3=34&page_size=60", "family": "Standard", "scan": "area"},
    {"id": "linescan", "url": f"{BASE}/Product/productListD3?depth2=10&depth3=36&page_size=60", "family": "Line Scan", "scan": "line"},
    {"id": "polar_gige", "url": f"{BASE}/Product/productListD3?depth2=11&depth3=37&page_size=60", "family": "Polarization", "scan": "area"},
    {"id": "polar_cl", "url": f"{BASE}/Product/productListD3?depth2=11&depth3=38&page_size=60", "family": "Polarization", "scan": "area"},
    {"id": "swir_gige", "url": f"{BASE}/Product/productListD3?depth2=19&depth3=47&page_size=60", "family": "SWIR", "scan": "area"},
    {"id": "swir_cl", "url": f"{BASE}/Product/productListD3?depth2=19&depth3=87&page_size=60", "family": "SWIR", "scan": "area"},
    {"id": "swir_cxp", "url": f"{BASE}/Product/productListD3?depth2=19&depth3=88&page_size=60", "family": "SWIR", "scan": "area"},
    {"id": "3cmos", "url": f"{BASE}/Product/productListD3?depth2=20&depth3=48&page_size=60", "family": "3CMOS", "scan": "area"},
    # parent lists catch any missing
    {"id": "std_all", "url": f"{BASE}/Product/productListD3?depth1=2&depth2=10&page_size=60", "family": "Standard", "scan": "area"},
    {"id": "polar_all", "url": f"{BASE}/Product/productListD3?depth1=2&depth2=11&page_size=60", "family": "Polarization", "scan": "area"},
    {"id": "swir_all", "url": f"{BASE}/Product/productListD3?depth1=2&depth2=19&page_size=60", "family": "SWIR", "scan": "area"},
]

RAW_DIR = _ROOT / "storage" / "raw" / "crevis"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

MODEL_RE = re.compile(
    r"\b([A-Z]{1,3}-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b"
)


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    pref = re.match(r"^([A-Z]{1,3})-", m)
    if pref:
        return pref.group(1)
    return "Crevis"


def parse_card_text(text: str) -> dict[str, Any]:
    """Parse list card like: MG-A241K-FL GigE, 5328 x 4608, Color, 4fps, Sony CMOS ..."""
    out: dict[str, Any] = {"_card_text": text}
    m = MODEL_RE.search(text)
    if m:
        out["model"] = m.group(1)
    # resolution
    rm = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", text)
    if rm:
        out["res_w"] = int(rm.group(1))
        out["res_h"] = int(rm.group(2))
        out["res_text"] = f"{rm.group(1)}x{rm.group(2)}"
    # fps
    fm = re.search(r"([\d.]+)\s*fps", text, re.I)
    if fm:
        try:
            out["fps"] = float(fm.group(1))
        except ValueError:
            pass
        out["fps_text"] = fm.group(0)
    # interface from keywords
    low = text.lower()
    if "coaxpress" in low or re.search(r"\bcxp\b", low):
        out["interface"] = "CXP"
    elif "cameralink" in low or "camera link" in low:
        out["interface"] = "CL"
    elif "usb 3" in low or "usb3" in low:
        out["interface"] = "USB3"
    elif "gige" in low:
        out["interface"] = "GigE"
    # color
    if re.search(r"\bSWIR\b", text, re.I) or "InGaAs" in text:
        out["color"] = "SWIR"
        out["color_zh"] = "SWIR"
    elif re.search(r"\bMono\b", text, re.I):
        out["color"] = "Mono"
        out["color_zh"] = "黑白"
    elif re.search(r"\bColor\b", text, re.I):
        out["color"] = "Color"
        out["color_zh"] = "彩色"
    # sensor
    sm = re.search(
        r"(IMX\s*\d+[A-Z0-9]*|GMAX\w+|EMERALD\s*\d*M?|InGaAs\s*IMX\d+|PYTHON\w+|AR\d+)",
        text,
        re.I,
    )
    if sm:
        out["sensor"] = re.sub(r"\s+", "", sm.group(1))
    if "Sony" in text or "IMX" in text.upper():
        out["chip_vendor_guess"] = "Sony"
    elif re.search(r"Gpixel|GMAX", text, re.I):
        out["chip_vendor_guess"] = "Gpixel"
    return out


def parse_detail_table(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    specs: dict[str, str] = {}
    if soup.title:
        specs["_page_title"] = soup.title.get_text(strip=True)
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2 and cells[0] and cells[1]:
                key = cells[0].strip()
                val = " | ".join(cells[1:]).strip()
                if key and val and key not in specs:
                    specs[key] = val
    return specs


def pick(specs: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in specs.items():
            if pk.startswith("_"):
                continue
            if k.lower() == pk.lower() or k.lower() in pk.lower():
                return pv
    return None


def map_interface(raw: str | None, fallback: str | None = None) -> str | None:
    s = f"{raw or ''} {fallback or ''}"
    low = s.lower().replace(" ", "")
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "cameralink" in low:
        return "CL"
    if "usb3" in low or "usb 3" in s.lower():
        return "USB3"
    if "usb2" in low:
        return "USB2"
    if "10g" in low:
        return "10GigE"
    if "gige" in low or "1000base" in low or "ethernet" in low:
        return "GigE"
    return fallback or (raw[:40] if raw else None)


def map_color(raw: str | None, model: str = "", fallback: str | None = None) -> tuple[str, str]:
    blob = f"{raw or ''} {model} {fallback or ''}".lower()
    if "swir" in blob or "ingaas" in blob:
        return "SWIR", "SWIR"
    if "polar" in blob:
        return "Polar", "偏振"
    if "mono" in blob or "chrome" in blob:
        return "Mono", "黑白"
    if "color" in blob or "colour" in blob or "bayer" in blob:
        return "Color", "彩色"
    # model suffix K/C often color, M mono (Crevis convention)
    mu = (model or "").upper()
    if re.search(r"-A\d+M|-R-|-A\d+R", mu) or mu.endswith("M") or "-M-" in mu:
        if re.search(r"K-|C-|L-|K$|C$", mu):
            pass
        elif re.search(r"M-|M$|R-|R$", mu):
            return "Mono", "黑白"
    if re.search(r"K-|K$|C-|C$|L-", mu):
        return "Color", "彩色"
    if fallback in {"Color", "Mono", "SWIR", "Polar"}:
        zh = {"Color": "彩色", "Mono": "黑白", "SWIR": "SWIR", "Polar": "偏振"}[fallback]
        return fallback, zh
    return "Mono", "黑白"


def is_linescan(model: str, family: str, card: str, scan_hint: str) -> bool:
    if scan_hint == "line":
        return True
    blob = f"{model} {family} {card}".lower()
    if "line scan" in blob or "linescan" in blob:
        return True
    # Crevis line models sometimes LG- / L-
    if re.match(r"^L[GMCX]-", model or "", re.I):
        return True
    return False


def map_product(
    rec: dict[str, Any],
    *,
    scraped_at: str,
) -> dict[str, Any] | None:
    model = (rec.get("model") or "").strip()
    if not model or model.lower().startswith("custom"):
        return None
    if "커스터" in model or "Customized" in model:
        return None

    specs = rec.get("_detail") or {}
    card = rec.get("_card_text") or ""

    res_raw = pick(specs, "Resolution") or rec.get("res_text")
    if res_raw and "x" in str(res_raw).lower():
        res_w, res_h, res_text = parse_resolution_hv(str(res_raw).replace("×", "x"))
        if not res_w and rec.get("res_w"):
            res_w, res_h, res_text = rec.get("res_w"), rec.get("res_h"), rec.get("res_text")
    else:
        res_w = rec.get("res_w")
        res_h = rec.get("res_h")
        res_text = rec.get("res_text")

    fps_raw = pick(specs, "Frame Rate") or rec.get("fps_text")
    fps = parse_fps(fps_raw) if fps_raw else rec.get("fps")
    if fps is None and rec.get("fps") is not None:
        fps = rec.get("fps")

    pixel = parse_pixel_um(pick(specs, "Pixel size", "Pixel Size"))
    sensor = pick(specs, "Sensor") or rec.get("sensor")
    if sensor:
        sm = re.search(r"(IMX\s*\d+[A-Z0-9]*|GMAX\w+|EMERALD\s*\d*M?)", sensor, re.I)
        sensor_name = re.sub(r"\s+", "", sm.group(1)) if sm else sensor[:40]
    else:
        sensor_name = rec.get("sensor")

    vendor = rec.get("chip_vendor_guess") or guess_sensor_vendor(sensor_name or "")
    if not vendor and sensor and re.search(r"sony|imx", sensor, re.I):
        vendor = "Sony"
    if not vendor and sensor and re.search(r"gpixel|gmax", sensor, re.I):
        vendor = "Gpixel"

    iface = map_interface(pick(specs, "Interface"), rec.get("interface"))
    color, color_zh = map_color(
        pick(specs, "Color / Mono", "Color"),
        model,
        rec.get("color"),
    )
    shutter = normalize_shutter(pick(specs, "Shutter"))
    optical = pick(specs, "Sensor size")
    mount = pick(specs, "Lens mount")
    if mount and re.search(r"c\s*mount", mount, re.I):
        mount = "C-mount"

    family = rec.get("_family") or "Standard"
    scan_line = is_linescan(model, family, card, rec.get("_scan") or "area")
    series = series_from_model(model)

    category = "面阵"
    if scan_line:
        category = "线阵"
    elif family == "SWIR":
        category = "SWIR面阵"
    elif family == "Polarization":
        category = "偏振相机"
    elif family == "3CMOS":
        category = "3CMOS"

    mp = parse_mp(res_text) if res_text else None
    if mp is None and res_w and res_h:
        mp = round(int(res_w) * int(res_h) / 1e6, 2)

    return {
        "model": model,
        "brand": "Crevis",
        "brand_en": "Crevis",
        "series": series,
        "category": category,
        "scan_type": "line-scan" if scan_line else "area-scan",
        "product_name": card[:120] if card else model,
        "family": family,
        "sensor": sensor_name,
        "sensor_raw": sensor or rec.get("sensor"),
        "chip_vendor_guess": vendor,
        "res_w": int(res_w) if res_w else None,
        "res_h": int(res_h) if res_h else None,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": fps,
        "fps_text": fps_raw or rec.get("fps_text"),
        "line_rate_khz": fps if scan_line and fps and fps > 100 else None,  # often listed as fps for line?
        "interface": iface,
        "lens_mount": mount,
        "url": rec.get("_url"),
        "docs_url": None,
        "source": rec.get("_list_url") or "crevis.co.kr",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": None,
        "product_idx": rec.get("_idx"),
    }


def discover_with_playwright(
    *, linescan_only: bool = False, no_detail: bool = False
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    products: dict[str, dict[str, Any]] = {}

    pages = LIST_PAGES
    if linescan_only:
        pages = [p for p in pages if p["scan"] == "line" or "line" in p["id"]]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            locale="ko-KR",
        )
        page.set_default_timeout(60000)

        for lp in pages:
            print(f"[list] {lp['id']} {lp['url']}", flush=True)
            try:
                page.goto(lp["url"], wait_until="commit", timeout=60000)
                page.wait_for_timeout(3000)
                try:
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(800)
                except Exception:
                    pass
                html = page.content()
            except Exception as e:
                print(f"  FAIL {e}", flush=True)
                continue
            (RAW_DIR / f"list_{lp['id']}.html").write_text(
                html, encoding="utf-8", errors="replace"
            )
            soup = BeautifulSoup(html, "html.parser")
            n = 0
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if not re.search(r"productView|ProductView", href, re.I):
                    continue
                m = re.search(r"idx=(\d+)", href)
                if not m:
                    continue
                idx = m.group(1)
                text = a.get_text(" ", strip=True)
                if not text or len(text) < 5:
                    continue
                if "커스터" in text and "Camera" in text and not MODEL_RE.search(text):
                    continue
                parsed = parse_card_text(text)
                if not parsed.get("model"):
                    continue
                url = urljoin(BASE + "/", href)
                # scan type: if on linescan page force line
                scan = lp["scan"]
                if lp["id"] == "linescan":
                    scan = "line"
                rec = {
                    **parsed,
                    "_idx": idx,
                    "_url": url,
                    "_list_url": lp["url"],
                    "_family": lp["family"],
                    "_scan": scan,
                    "_list_id": lp["id"],
                }
                if idx not in products:
                    products[idx] = rec
                    n += 1
                else:
                    # merge richer card
                    prev = products[idx]
                    if len(text) > len(prev.get("_card_text") or ""):
                        products[idx] = {**prev, **rec}
            print(f"  new={n} total={len(products)}", flush=True)

        # detail enrichment
        if not no_detail:
            items = list(products.items())
            for i, (idx, rec) in enumerate(items, 1):
                url = rec["_url"]
                print(f"[detail] {i}/{len(items)} idx={idx} {rec.get('model')}", flush=True)
                try:
                    page.goto(url, wait_until="commit", timeout=60000)
                    page.wait_for_timeout(2200)
                    html = page.content()
                except Exception as e:
                    print(f"  FAIL {e}", flush=True)
                    continue
                (RAW_DIR / f"detail_{idx}.html").write_text(
                    html[:600000], encoding="utf-8", errors="replace"
                )
                specs = parse_detail_table(html)
                rec["_detail"] = specs
                time.sleep(0.25)

        browser.close()

    (RAW_DIR / "all_products.json").write_text(
        json.dumps(list(products.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    rows = []
    for rec in products.values():
        row = map_product(rec, scraped_at=scraped_at)
        if row:
            rows.append(row)
    print(f"[fetch] rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_products.json"
    if not path.exists():
        raise FileNotFoundError("all_products.json missing")
    products = json.loads(path.read_text(encoding="utf-8"))
    # re-attach detail from html if present
    rows = []
    for rec in products:
        idx = rec.get("_idx")
        dpath = RAW_DIR / f"detail_{idx}.html"
        if dpath.exists() and not rec.get("_detail"):
            rec["_detail"] = parse_detail_table(
                dpath.read_text(encoding="utf-8", errors="replace")
            )
        row = map_product(rec, scraped_at=scraped_at)
        if row:
            rows.append(row)
    print(f"[cache] products={len(products)} rows={len(rows)}", flush=True)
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

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "fps", "interface", "pixel_um", "sensor", "url")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return sorted(
        best.values(),
        key=lambda x: (x.get("scan_type") or "", x.get("series") or "", x.get("model") or ""),
    )


def write_bundle(
    rows: list[dict[str, Any]],
    *,
    stem: str,
    sheet: str,
    desktop: str,
    title: str,
) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / f"{stem}.json"
    cpath = CLEAN_DIR / f"{stem}.csv"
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

    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("sensor", "传感器"),
        ("chip_vendor_guess", "芯片厂商"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("optical_format", "靶面"),
        ("fps", "帧率"),
        ("fps_text", "帧率原文"),
        ("line_rate_khz", "行频_kHz"),
        ("shutter", "快门"),
        ("color", "颜色"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = sheet[:31]
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1B4F72")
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(len(rows), 1) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 18

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = title
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A8"] = "数据来源: crevis.co.kr Product (Playwright)"
    ws2["A10"] = "系列"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / f"{stem}.xlsx"
    out2 = DESKTOP / desktop
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / desktop.replace(".xlsx", "_新.xlsx")
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Crevis Korea camera adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--linescan-only", action="store_true")
    ap.add_argument("--no-detail", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
        if args.linescan_only:
            rows = [r for r in rows if r.get("scan_type") == "line-scan"]
    else:
        rows = discover_with_playwright(
            linescan_only=args.linescan_only, no_detail=args.no_detail
        )

    area = [r for r in rows if r.get("scan_type") != "line-scan"]
    line = [r for r in rows if r.get("scan_type") == "line-scan"]

    if not args.linescan_only:
        write_bundle(
            area,
            stem="crevis_cameras",
            sheet="Crevis面阵",
            desktop="Crevis_面阵相机列表.xlsx",
            title="Crevis 크래비스（韩国）— 工业面阵相机",
        )
        print(
            f"[summary area] n={len(dedupe(area))} "
            f"series={Counter(r.get('series') for r in area).most_common(8)}",
            flush=True,
        )

    if line or args.linescan_only:
        write_bundle(
            line,
            stem="crevis_linescan_cameras",
            sheet="Crevis线阵",
            desktop="Crevis_线阵相机列表.xlsx",
            title="Crevis 크래비스（韩国）— 线阵相机",
        )
        print(
            f"[summary line] n={len(dedupe(line))} "
            f"models={[r.get('model') for r in dedupe(line)[:10]]}",
            flush=True,
        )
    else:
        print("[summary line] 0 models in Line Scan category", flush=True)

    (RAW_DIR / "import_meta.json").write_text(
        json.dumps(
            {
                "brand": "Crevis",
                "brand_zh": "克雷维斯/크래비스",
                "country": "Korea",
                "area_count": len(dedupe(area)) if not args.linescan_only else 0,
                "line_count": len(dedupe(line)),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
