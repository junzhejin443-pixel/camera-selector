"""
Teledyne e2v line-scan camera adapter.

Sources:
  1) ELiiXA+ live table  /products/eliixa-plus/
  2) UNiiQA+ Wayback table (live page often broken)
  3) Model Finder Line Scan → OctoPlus / EV71*

Usage:
  python -m scrapers.brands.e2v.adapter_linescan
  python -m scrapers.brands.e2v.adapter_linescan --from-cache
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from playwright.sync_api import sync_playwright

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_pixel_um, parse_resolution_hv  # noqa: E402

BASE = "https://www.teledynevisionsolutions.com"
ELIIXA_URL = f"{BASE}/products/eliixa-plus/"
UNIIQA_LIVE = f"{BASE}/products/uniiqa-plus/?vertical=tvs-dalsa-oem&segment=tvs"
UNIIQA_WAYBACK = (
    "https://web.archive.org/web/20250216223347id_/"
    "https://www.teledynevisionsolutions.com/products/uniiqa-plus/"
)
FINDER_URL = f"{BASE}/categories/cameras/modelselector/?f4872=Line%20Scan"

RAW_DIR = _ROOT / "storage" / "raw" / "e2v"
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

MODEL_RE = re.compile(r"(EV71[A-Z0-9\-]+)", re.I)


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—", "N/A"}:
        return None, s
    m = re.search(r"([\d.,]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "hz" and val >= 1000:
        val = val / 1000.0
    return val, s


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    # multi: take first token for primary interface
    first = re.split(r"[,/]", s)[0].strip()
    low = first.lower()
    compact = low.replace(" ", "").replace("-", "")
    if "nbase" in compact or re.search(r"\b5\s*g", low) or "5gig" in compact:
        return "5GigE"
    if "10g" in compact or "10gige" in compact:
        return "10GigE"
    if "gige" in compact or "gigabit" in compact:
        return "GigE"
    if "coax" in compact or "cxp" in compact:
        return "CXP"
    if "cameralink" in compact or compact in {"cl"}:
        return "CL"
    if "usb3" in compact or "usb3.0" in compact:
        return "USB3"
    if "usb" in compact:
        return "USB"
    return first[:40]


def map_color(spectrum: str | None, product: str | None) -> tuple[str | None, str | None]:
    blob = f"{spectrum or ''} {product or ''}".lower()
    if "color" in blob or "colour" in blob or "bayer" in blob:
        return "Color", "彩色"
    if "mono" in blob:
        return "Mono", "黑白"
    if "swir" in blob:
        return "SWIR", "SWIR"
    # model code: YC4C / YC1C color, YC4M / YC1M mono
    m = re.search(r"EV71YC\d([CM])", product or "", re.I)
    if m:
        return ("Color", "彩色") if m.group(1).upper() == "C" else ("Mono", "黑白")
    return None, None


def series_from(product: str, model: str) -> str:
    blob = f"{product} {model}"
    if re.search(r"uniiqa", blob, re.I):
        return "UNiiQA+"
    if re.search(r"eliixa", blob, re.I):
        return "ELiiXA+"
    if re.search(r"octoplus", blob, re.I) or model.upper().startswith("EV71YO"):
        return "OctoPlus"
    if model.upper().startswith("EV71YC4"):
        return "ELiiXA+"
    if model.upper().startswith("EV71YC1"):
        return "UNiiQA+"
    return "e2v"


def category_from_res(res_w: int | None, res_text: str | None, product: str) -> str:
    blob = f"{res_text or ''} {product or ''}".upper()
    if re.search(r"16K|16384", blob) or (res_w and res_w >= 12000):
        return "16K"
    if re.search(r"12K|12288", blob) or (res_w and res_w >= 10000):
        return "12K"
    if re.search(r"8K|8192", blob) or (res_w and res_w >= 6000):
        return "8K"
    if re.search(r"4K|4096", blob) or (res_w and res_w >= 3000):
        return "4K"
    if re.search(r"2K|2048", blob) or (res_w and res_w >= 1000):
        return "2K"
    return "线阵"


def parse_product_cell(text: str) -> tuple[str, str]:
    """Return (product_name, model_code)."""
    parts = [p.strip() for p in (text or "").split("\n") if p.strip()]
    model = ""
    for p in reversed(parts):
        m = MODEL_RE.search(p)
        if m:
            model = m.group(1)
            break
    if not model:
        m = MODEL_RE.search(text or "")
        model = m.group(1) if m else ""
    name = parts[0] if parts else (text or "")
    # strip model from end of name if duplicated
    name = MODEL_RE.sub("", name).strip(" -,\t")
    return name, model


def map_table_row(
    cells: list[str],
    *,
    family_hint: str,
    scraped_at: str,
    source: str,
    colmap: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    """
    Generic row mapper.
    Default ELiiXA/UNiiQA cols:
      0 Product, 1 Resolution, 2 Spectrum, 3 Interface, 4 Pixel, 5 Line Rate, 6 Status
    Finder cols:
      0 Product, 1 H.Res, 2 Line Rate, 3 Pixel, 4 Interface, 5 Spectrum, 6 Price
    """
    if not cells:
        return None
    joined = " ".join(cells).lower()
    if "product" in joined and ("resolution" in joined or "line rate" in joined):
        return None

    product_text = cells[0] if cells else ""
    product_name, model = parse_product_cell(product_text)
    if not model:
        return None

    # detect layout
    is_finder = bool(colmap and colmap.get("layout") == "finder")
    if is_finder:
        res_raw = cells[1] if len(cells) > 1 else None
        rate_raw = cells[2] if len(cells) > 2 else None
        pixel_raw = cells[3] if len(cells) > 3 else None
        iface_raw = cells[4] if len(cells) > 4 else None
        spectrum = cells[5] if len(cells) > 5 else None
        status = cells[6] if len(cells) > 6 else None
    else:
        res_raw = cells[1] if len(cells) > 1 else None
        spectrum = cells[2] if len(cells) > 2 else None
        iface_raw = cells[3] if len(cells) > 3 else None
        pixel_raw = cells[4] if len(cells) > 4 else None
        rate_raw = cells[5] if len(cells) > 5 else None
        status = cells[6] if len(cells) > 6 else None

    res_w = res_h = res_text = None
    if res_raw:
        # pure number horizontal
        if re.fullmatch(r"\d{3,6}", str(res_raw).replace(",", "").strip()):
            res_w = int(str(res_raw).replace(",", ""))
            res_h = 1
            res_text = str(res_raw)
        else:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("×", "x").replace("*", "x")
            )

    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)
    try:
        pixel = float(str(pixel_raw).replace(",", "")) if pixel_raw else None
    except ValueError:
        pixel = parse_pixel_um(str(pixel_raw) if pixel_raw else None)

    color, color_zh = map_color(spectrum, product_name + " " + model)
    series = series_from(product_name + " " + family_hint, model)
    cat = category_from_res(res_w, res_text, product_name)
    scan_type = "multi-line" if res_h and res_h > 1 else "line-scan"

    status_s = (status or "").split("\n")[0].strip() if status else None
    if status_s and re.search(r"discontinued|obsolete", status_s, re.I):
        status_norm = "discontinued"
    elif status_s and re.search(r"production|request", status_s, re.I):
        status_norm = "in_production"
    else:
        status_norm = status_s or "online"

    url = f"{BASE}/products/{series.lower().replace('+', '-plus').replace(' ', '-')}/?model={model}"
    if series == "UNiiQA+":
        url = f"{BASE}/products/uniiqa-plus/?model={model}"
    elif series == "ELiiXA+":
        url = f"{BASE}/products/eliixa-plus/?model={model}"
    elif series == "OctoPlus":
        url = f"{BASE}/categories/cameras/modelselector/?f4872=Line%20Scan"

    return {
        "model": model,
        "brand": "e2v",
        "brand_en": "Teledyne e2v",
        "series": series,
        "category": cat,
        "scan_type": scan_type,
        "product_name": product_name or model,
        "sensor": None,
        "sensor_raw": None,
        "chip_vendor_guess": "e2v",
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "spectrum": (spectrum or None),
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": map_interface(iface_raw),
        "lens_mount": None,
        "url": url,
        "docs_url": None,
        "source": source,
        "status": status_norm,
        "scraped_at": scraped_at,
        "remark": "Legacy family" if series in {"UNiiQA+", "ELiiXA+"} else None,
    }


def scrape_eliixa(timeout_ms: int = 120000) -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    print("[eliixa]", ELIIXA_URL, flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        page.goto(ELIIXA_URL, wait_until="domcontentloaded", timeout=timeout_ms)
        time.sleep(6)
        for _ in range(35):
            page.mouse.wheel(0, 3500)
            time.sleep(0.1)
        raw = page.evaluate(
            """() => {
            const out = [];
            document.querySelectorAll('table tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                if (cells.length >= 5) out.push(cells);
            });
            return out;
        }"""
        )
        browser.close()
    (RAW_DIR / "eliixa_rows.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = []
    for cells in raw:
        r = map_table_row(
            cells,
            family_hint="ELiiXA+",
            scraped_at=scraped_at,
            source="teledynevisionsolutions.com/products/eliixa-plus",
        )
        if r:
            rows.append(r)
    print(f"[eliixa] {len(rows)}", flush=True)
    return rows


def scrape_uniiqa_wayback() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    print("[uniiqa] wayback", UNIIQA_WAYBACK[:70], flush=True)
    r = SESSION.get(UNIIQA_WAYBACK, timeout=90)
    r.raise_for_status()
    (RAW_DIR / "uniiqa_wayback.html").write_text(
        r.text[:900000], encoding="utf-8", errors="replace"
    )
    soup = BeautifulSoup(r.text, "html.parser")
    raw = []
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) >= 5:
            raw.append(cells)
    (RAW_DIR / "uniiqa_wayback_rows.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = []
    for cells in raw:
        # wayback product cell is single-line "UNiiQA+ ... EV71..."
        r = map_table_row(
            cells,
            family_hint="UNiiQA+",
            scraped_at=scraped_at,
            source="web.archive.org uniiqa-plus (2025-02)",
        )
        if r:
            r["remark"] = (r.get("remark") or "") + "; UNiiQA+ from Wayback snapshot"
            rows.append(r)
    print(f"[uniiqa] {len(rows)}", flush=True)
    return rows


def scrape_finder_e2v(timeout_ms: int = 120000) -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    print("[finder]", FINDER_URL, flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        page.goto(FINDER_URL, wait_until="domcontentloaded", timeout=timeout_ms)
        time.sleep(7)
        for _ in range(45):
            page.mouse.wheel(0, 4000)
            time.sleep(0.12)
        raw = page.evaluate(
            """() => {
            const out = [];
            document.querySelectorAll('table tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                if (cells.length >= 5) out.push(cells);
            });
            return out;
        }"""
        )
        browser.close()
    (RAW_DIR / "finder_linescan_rows.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = []
    for cells in raw:
        blob = " ".join(cells)
        if not re.search(r"octoplus|EV71YO|EV71YC|e2v", blob, re.I):
            continue
        # skip pure DALSA Linea etc.
        if re.search(r"\bLinea\b|Piranha|AxCIS|Tetra", cells[0] or "", re.I) and not re.search(
            r"octoplus|EV71", cells[0] or "", re.I
        ):
            continue
        r = map_table_row(
            cells,
            family_hint="OctoPlus",
            scraped_at=scraped_at,
            source="modelselector Line Scan",
            colmap={"layout": "finder"},
        )
        if r:
            rows.append(r)
    print(f"[finder e2v] {len(rows)}", flush=True)
    return rows


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    try:
        rows.extend(scrape_eliixa())
    except Exception as e:
        print(f"[eliixa] FAIL {e}", flush=True)
    try:
        rows.extend(scrape_uniiqa_wayback())
    except Exception as e:
        print(f"[uniiqa] FAIL {e}", flush=True)
    try:
        rows.extend(scrape_finder_e2v())
    except Exception as e:
        print(f"[finder] FAIL {e}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    mapping = [
        ("eliixa_rows.json", "ELiiXA+", "teledynevisionsolutions.com/eliixa-plus", None),
        (
            "uniiqa_wayback_rows.json",
            "UNiiQA+",
            "web.archive.org uniiqa-plus",
            None,
        ),
        ("finder_linescan_rows.json", "OctoPlus", "modelselector", {"layout": "finder"}),
    ]
    for fname, fam, src, colmap in mapping:
        path = RAW_DIR / fname
        if not path.exists():
            print(f"[cache] missing {fname}", flush=True)
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        n0 = len(rows)
        for cells in raw:
            if colmap and colmap.get("layout") == "finder":
                blob = " ".join(cells)
                if not re.search(r"octoplus|EV71YO|EV71YC|e2v", blob, re.I):
                    continue
            r = map_table_row(
                cells,
                family_hint=fam,
                scraped_at=scraped_at,
                source=src,
                colmap=colmap,
            )
            if r:
                if "wayback" in src and r.get("series") == "UNiiQA+":
                    r["remark"] = (r.get("remark") or "") + "; Wayback snapshot"
                rows.append(r)
        print(f"[cache] {fname} +{len(rows)-n0}", flush=True)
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
                for f in (
                    "res_w",
                    "line_rate_khz",
                    "interface",
                    "pixel_um",
                    "color",
                )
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
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "e2v_linescan_cameras.json"
    cpath = CLEAN_DIR / "e2v_linescan_cameras.csv"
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

    (RAW_DIR / "linescan_import_meta.json").write_text(
        json.dumps(
            {
                "brand": "e2v",
                "brand_en": "Teledyne e2v",
                "category": "line-scan",
                "count": len(rows),
                "sources": [
                    "eliixa-plus live",
                    "uniiqa-plus wayback 2025-02",
                    "modelselector Line Scan (OctoPlus)",
                ],
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("spectrum", "光谱"),
        ("interface", "接口"),
        ("status", "产品状态"),
        ("url", "产品页"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "e2v线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")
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
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["F"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Teledyne e2v — 工业线阵（UNiiQA+ / ELiiXA+ / OctoPlus）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"在产: {sum(1 for r in rows if r.get('status') == 'in_production')}"
    ws2["A8"] = f"停产/Legacy: {sum(1 for r in rows if r.get('status') == 'discontinued')}"
    ws2["A9"] = "UNiiQA+ 来自 Wayback（官网表失效）；ELiiXA+ 多为 Discontinued"
    ws2["A10"] = "Elite 线扫传感器未收录（非整机相机）"
    ws2["A12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "分类"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J12"] = "颜色"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 13):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "e2v_linescan_cameras.xlsx"
    out2 = DESKTOP / "E2V_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "E2V_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Teledyne e2v line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = fetch_all()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "e2v_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print("[summary] status", Counter(r.get("status") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} res={s.get('res_text')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')} series={s.get('series')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
