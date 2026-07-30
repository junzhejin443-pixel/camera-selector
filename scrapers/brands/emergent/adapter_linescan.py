"""
Emergent Vision Technologies line-scan + TDI adapter.

Series (official product tables):
  PACE   LR*   10GigE SFP+   — line scan / TDI
  ACCEL  LB*   25GigE SFP28  — line scan / TDI
  PINNACLE LZ* 100GigE QSFP28 — line scan / TDI

Does NOT overwrite area-scan emergent_cameras.*.

Usage:
  python -m scrapers.brands.emergent.adapter_linescan
  python -m scrapers.brands.emergent.adapter_linescan --from-cache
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

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_pixel_um  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://emergentvisiontec.com"

# Series listing pages with full product comparison tables
SERIES_PAGES: list[dict[str, Any]] = [
    {
        "series": "PACE",
        "prefix": "LR",
        "iface": "10GigE",
        "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/",
    },
    {
        "series": "ACCEL",
        "prefix": "LB",
        "iface": "25GigE",
        "url": f"{BASE}/products/accel-lb-25gige-cameras-rdma-line-scan/",
    },
    {
        "series": "PINNACLE",
        "prefix": "LZ",
        "iface": "100GigE",
        "url": f"{BASE}/products/pinnacle-lz-100gige-cameras-rdma-line-scan/",
    },
]

# Curated fallback when network fails (from official tables 2026-05)
CATALOG: list[dict[str, Any]] = [
    # PACE 10GigE
    {"model": "LR-4KG35", "series": "PACE", "res_text": "4Kx2", "res_w": 4096, "res_h": 2, "line_rate_khz": 84.4, "tri_rate_khz": 42.6, "interface": "10GigE", "sensor_raw": "Gpixel GL3504", "pixel_um": 3.5, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/lr-4kg35/"},
    {"model": "LR-8KG7", "series": "PACE", "res_text": "8Kx4", "res_w": 8192, "res_h": 4, "line_rate_khz": 150.0, "tri_rate_khz": 50.0, "interface": "10GigE", "sensor_raw": "Gpixel GL7008", "pixel_um": 7.0, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/lr-8kg7/"},
    {"model": "LR-8KG", "series": "PACE", "res_text": "8Kx16", "res_w": 8192, "res_h": 16, "line_rate_khz": 137.0, "tri_rate_khz": 45.0, "interface": "10GigE", "sensor_raw": "Gpixel GL0816", "pixel_um": 5.0, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/lr-8kg/"},
    {"model": "LRT-9KG5-M", "series": "PACE", "res_text": "9K 256 TDI", "res_w": 9216, "res_h": 256, "line_rate_khz": 121.0, "tri_rate_khz": 40.0, "interface": "10GigE", "sensor_raw": "Gpixel GLT5009BSI", "pixel_um": 5.0, "chroma": "Mono", "scan_type": "TDI", "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/lrt-9kg5/", "tdi_stages": 256},
    {"model": "LR-16KG35", "series": "PACE", "res_text": "16Kx2", "res_w": 16384, "res_h": 2, "line_rate_khz": 70.0, "tri_rate_khz": 23.0, "interface": "10GigE", "sensor_raw": "Gpixel GL3516", "pixel_um": 3.5, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/lr-16kg35/"},
    {"model": "LR-16KG5", "series": "PACE", "res_text": "16Kx16", "res_w": 16384, "res_h": 16, "line_rate_khz": 74.0, "tri_rate_khz": 25.0, "interface": "10GigE", "sensor_raw": "Gpixel GL5016", "pixel_um": 5.0, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/pace-lr-10gige-cameras-rdma-line-scan/lr-16kg5/"},
    # ACCEL 25GigE
    {"model": "LB-8KG7", "series": "ACCEL", "res_text": "8Kx4", "res_w": 8192, "res_h": 4, "line_rate_khz": 240.0, "tri_rate_khz": 80.0, "interface": "25GigE", "sensor_raw": "Gpixel GL7008", "pixel_um": 7.0, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/accel-lb-25gige-cameras-rdma-line-scan/accel-lb-8kg7/"},
    {"model": "LBT-9KG5-M", "series": "ACCEL", "res_text": "9K 256 TDI", "res_w": 9216, "res_h": 256, "line_rate_khz": 304.0, "tri_rate_khz": 100.0, "interface": "25GigE", "sensor_raw": "Gpixel GLT5009BSI", "pixel_um": 5.0, "chroma": "Mono", "scan_type": "TDI", "url": f"{BASE}/products/accel-lb-25gige-cameras-rdma-line-scan/accel-lbt-9kg5/", "tdi_stages": 256},
    {"model": "LB-16KG35", "series": "ACCEL", "res_text": "16Kx2", "res_w": 16384, "res_h": 2, "line_rate_khz": 120.0, "tri_rate_khz": 60.0, "interface": "25GigE", "sensor_raw": "Gpixel GL3516", "pixel_um": 3.5, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/accel-lb-25gige-cameras-rdma-line-scan/accel-lb-16kg35/"},
    {"model": "LB-16KG5", "series": "ACCEL", "res_text": "16Kx16", "res_w": 16384, "res_h": 16, "line_rate_khz": 180.0, "tri_rate_khz": 60.0, "interface": "25GigE", "sensor_raw": "Gpixel GL5016", "pixel_um": 5.0, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/accel-lb-25gige-cameras-rdma-line-scan/accel-lb-16kg5/"},
    # PINNACLE 100GigE
    {"model": "LZT-8KG5-M", "series": "PINNACLE", "res_text": "8K 256 TDI", "res_w": 8192, "res_h": 256, "line_rate_khz": 1000.0, "tri_rate_khz": None, "interface": "100GigE", "sensor_raw": "Gpixel GLT5008BSI", "pixel_um": 5.0, "chroma": "Mono", "scan_type": "TDI", "url": f"{BASE}/products/pinnacle-lz-100gige-cameras-rdma-line-scan/pinnacle-lzt-8kg5/", "tdi_stages": 256},
    {"model": "LZT-16KG5-M", "series": "PINNACLE", "res_text": "16K 256 TDI", "res_w": 16384, "res_h": 256, "line_rate_khz": 500.0, "tri_rate_khz": None, "interface": "100GigE", "sensor_raw": "Gpixel GLT5016BSI", "pixel_um": 5.0, "chroma": "Mono", "scan_type": "TDI", "url": f"{BASE}/products/pinnacle-lz-100gige-cameras-rdma-line-scan/pinnacle-lzt-16kg5/", "tdi_stages": 256},
    {"model": "LZ-16KG5", "series": "PINNACLE", "res_text": "16Kx16", "res_w": 16384, "res_h": 16, "line_rate_khz": 400.0, "tri_rate_khz": 133.0, "interface": "100GigE", "sensor_raw": "Gpixel GL5016", "pixel_um": 5.0, "chroma": "Mono/Color", "scan_type": "line-scan", "url": f"{BASE}/products/pinnacle-lz-100gige-cameras-rdma-line-scan/pinnacle-lz-16kg5/"},
]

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
    }
)

MODEL_RE = re.compile(
    r"\b((?:LRT|LBT|LZT|LR|LB|LZ|TLR|TLB|TLZ)[T]?-?\d*[A-Z]*-?\d*[A-Z0-9\-]*)\b",
    re.I,
)


def http_get(url: str, tries: int = 4) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=55)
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


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip().replace("㎑", "kHz").replace(",", "")
    if s in {"-", "—", "–", "N/A", ""}:
        return None, s
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|mhz|hz)?", s, re.I)
    if not m:
        return None, s[:40]
    try:
        val = float(m.group(1))
    except ValueError:
        return None, s[:40]
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit in ("mhz",):
        val *= 1000
    elif unit in ("hz",):
        val /= 1000
    return val, s[:40]


def parse_res_line(raw: str) -> tuple[int | None, int | None, str | None, bool, int | None]:
    """
    Parse '4Kx2', '8Kx16', '9K 256 TDI', '16K 256 TDI'.
    Returns res_w, res_h, res_text, is_tdi, tdi_stages.
    """
    s = (raw or "").strip().replace("×", "x").replace("X", "x")
    if not s:
        return None, None, None, False, None
    is_tdi = "TDI" in s.upper()
    tdi_stages = None
    m_tdi = re.search(r"(\d+)\s*K?\s*(\d+)\s*TDI", s, re.I)
    if m_tdi:
        # 9K 256 TDI or 8K 256 TDI
        k = int(m_tdi.group(1))
        stages = int(m_tdi.group(2))
        w = k * 1000 if k < 100 else k  # 9 → 9000? Actually 9K = 9216 often; use k*1024 if common
        # Emergent uses 9K ≈ 9216 for GLT5009; 8K for GLT5008
        if k in (8, 9, 16):
            w = {8: 8192, 9: 9216, 16: 16384}[k]
        else:
            w = k * 1024
        return w, stages, s, True, stages
    m = re.search(r"(\d+)\s*K\s*x\s*(\d+)", s, re.I)
    if m:
        k, h = int(m.group(1)), int(m.group(2))
        w = {4: 4096, 8: 8192, 16: 16384}.get(k, k * 1024)
        return w, h, f"{k}Kx{h}", is_tdi, tdi_stages
    m2 = re.search(r"(\d{3,5})\s*x\s*(\d{1,4})", s, re.I)
    if m2:
        return int(m2.group(1)), int(m2.group(2)), f"{m2.group(1)}x{m2.group(2)}", is_tdi, tdi_stages
    return None, None, s, is_tdi, tdi_stages


def map_chroma(raw: str | None) -> tuple[str, str]:
    s = (raw or "").lower()
    if "polar" in s:
        return "Polarization", "偏振"
    if "mono" in s and "color" in s:
        return "Mono/Color", "黑白/彩色"
    if "color" in s and "mono" not in s:
        return "Color", "彩色"
    if "mono" in s:
        return "Mono", "黑白"
    return "Mono/Color", "黑白/彩色"


def map_interface(raw: str | None, series_iface: str | None = None) -> str | None:
    blob = f"{raw or ''} {series_iface or ''}".lower().replace(" ", "")
    if "100g" in blob:
        return "100GigE"
    if "25g" in blob:
        return "25GigE"
    if "10g" in blob:
        return "10GigE"
    return series_iface


def catalog_to_rows(scraped_at: str, items: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for c in items or CATALOG:
        color, color_zh = map_chroma(c.get("chroma"))
        scan = c.get("scan_type") or ("TDI" if "TDI" in (c.get("res_text") or "").upper() else "line-scan")
        category = "TDI线阵" if scan == "TDI" else "线阵"
        sensor = c.get("sensor_raw") or ""
        sens_code = re.sub(r"^Gpixel\s+", "", sensor, flags=re.I).strip() or None
        vendor = guess_sensor_vendor(sens_code or sensor) if sens_code else "Gpixel"
        if vendor in (None, "Unknown"):
            vendor = "Gpixel"
        remark_parts = []
        if c.get("tri_rate_khz"):
            remark_parts.append(f"tri/dual_rate={c['tri_rate_khz']}kHz")
        if c.get("tdi_stages"):
            remark_parts.append(f"TDI_stages={c['tdi_stages']}")
        rows.append(
            {
                "model": c["model"],
                "brand": "Emergent",
                "brand_en": "Emergent Vision Technologies",
                "series": c.get("series"),
                "category": category,
                "scan_type": scan,
                "product_name": c["model"],
                "sensor": sens_code,
                "sensor_raw": sensor,
                "chip_vendor_guess": vendor,
                "res_w": c.get("res_w"),
                "res_h": c.get("res_h"),
                "res_text": c.get("res_text"),
                "pixel_um": c.get("pixel_um"),
                "optical_format": None,
                "shutter": None,
                "color": color,
                "color_zh": color_zh,
                "mp": None,
                "fps": None,
                "line_rate_khz": c.get("line_rate_khz"),
                "line_rate_text": f"{c['line_rate_khz']}kHz" if c.get("line_rate_khz") else None,
                "interface": map_interface(c.get("interface"), c.get("interface")),
                "lens_mount": None,
                "url": c.get("url"),
                "docs_url": None,
                "source": c.get("url") or BASE,
                "status": "online",
                "scraped_at": scraped_at,
                "remark": "; ".join(remark_parts) if remark_parts else None,
            }
        )
    return rows


def parse_series_table(html: str, meta: dict[str, Any]) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows_raw = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows_raw.append(cells)
        if len(rows_raw) < 2:
            continue
        header = [h.lower() for h in rows_raw[0]]
        hblob = " ".join(header)
        if "model" not in hblob or "line rate" not in hblob:
            continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(header):
                    if n in h:
                        return i
            return None

        i_model = col("model")
        i_chroma = col("chroma")
        i_res = col("resolution")
        i_rate = col("line rate")
        i_tri = col("tri", "dual")
        i_iface = col("interface")
        i_sensor = col("sensor")
        i_pix = col("pixel")
        if i_model is None:
            continue

        for cells in rows_raw[1:]:
            if len(cells) <= i_model:
                continue
            # model may be link text
            model_cell = cells[i_model]
            m = MODEL_RE.search(model_cell) or re.search(
                r"\b([A-Z]{2,3}T?-?\d[A-Z0-9\-]*)\b", model_cell, re.I
            )
            if not m:
                # try any cell
                for c in cells:
                    m = MODEL_RE.search(c)
                    if m:
                        break
            if not m:
                continue
            model = m.group(1).upper().replace(" ", "")
            # normalize LRT-9KG5-M style
            model = re.sub(r"^LRT", "LRT", model)
            model = re.sub(r"^LBT", "LBT", model)
            model = re.sub(r"^LZT", "LZT", model)

            def cell(i: int | None) -> str:
                if i is None or i >= len(cells):
                    return ""
                return cells[i].strip()

            res_raw = cell(i_res)
            res_w, res_h, res_text, is_tdi, tdi_stages = parse_res_line(res_raw)
            rate, rate_txt = parse_line_rate(cell(i_rate))
            tri, _ = parse_line_rate(cell(i_tri))
            pix = parse_pixel_um(cell(i_pix))
            sensor = cell(i_sensor)
            if sensor and not sensor.lower().startswith("gpixel"):
                if re.search(r"GL|GMAX|GSPRINT", sensor, re.I):
                    sensor = f"Gpixel {sensor}"
            chroma = cell(i_chroma) or "Mono, Color"
            iface = map_interface(cell(i_iface), meta.get("iface"))
            # URL from links in row
            url = meta["url"]
            for a in table.find_all("a", href=True):
                if model.lower().replace("-", "") in a.get_text(" ", strip=True).lower().replace("-", "") or model.lower() in a["href"].lower():
                    href = a["href"]
                    if href.startswith("http"):
                        url = href
                    elif href.startswith("/"):
                        url = BASE + href
                    break

            scan = "TDI" if is_tdi or "TDI" in res_raw.upper() or "T" in model[1:4] and "TDI" in (res_raw + model).upper() else "line-scan"
            if re.search(r"LRT|LBT|LZT|TLR|TLB|TLZ", model, re.I) or "TDI" in res_raw.upper():
                scan = "TDI"

            out.append(
                {
                    "model": model,
                    "series": meta["series"],
                    "res_text": res_text or res_raw,
                    "res_w": res_w,
                    "res_h": res_h,
                    "line_rate_khz": rate,
                    "tri_rate_khz": tri,
                    "interface": iface,
                    "sensor_raw": sensor,
                    "pixel_um": pix,
                    "chroma": chroma,
                    "scan_type": scan,
                    "tdi_stages": tdi_stages or (res_h if scan == "TDI" and res_h and res_h >= 64 else None),
                    "url": url,
                }
            )
    return out


def discover_and_fetch() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages_dir = RAW_DIR / "linescan_pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    collected: list[dict[str, Any]] = []
    for sp in SERIES_PAGES:
        print(f"[series] {sp['series']} {sp['url']}", flush=True)
        r = http_get(sp["url"])
        if not r:
            print("  FAIL fetch", flush=True)
            continue
        (pages_dir / f"series_{sp['series'].lower()}.html").write_text(
            r.text[:900000], encoding="utf-8", errors="replace"
        )
        part = parse_series_table(r.text, sp)
        print(f"  table models={len(part)}", flush=True)
        collected.extend(part)
        time.sleep(0.35)

    if not collected:
        print("[fallback] using curated CATALOG", flush=True)
        collected = list(CATALOG)
    else:
        # merge catalog for any missing models
        have = {c["model"].upper() for c in collected}
        for c in CATALOG:
            if c["model"].upper() not in have:
                collected.append(c)
                print(f"  +catalog {c['model']}", flush=True)

    (RAW_DIR / "linescan_all_products.json").write_text(
        json.dumps(collected, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = catalog_to_rows(scraped_at, collected)
    print(f"[fetch] rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "linescan_all_products.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = catalog_to_rows(scraped_at, data)
        print(f"[cache] {len(data)} → {len(rows)}", flush=True)
        return rows
    print("[cache] missing — using CATALOG", flush=True)
    return catalog_to_rows(scraped_at)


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
                for f in ("res_w", "line_rate_khz", "sensor", "interface", "pixel_um", "url")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return sorted(
        best.values(),
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直/级数"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "线频_kHz"),
        ("line_rate_text", "线频原文"),
        ("interface", "接口"),
        ("color", "颜色"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Emergent线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for col, (_, title) in enumerate(cols, 1):
        cell = ws.cell(1, col, title)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"

    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    xpath = CLEAN_DIR / "emergent_linescan_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "Emergent_线阵相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "emergent_linescan_cameras.json"
    cpath = CLEAN_DIR / "emergent_linescan_cameras.csv"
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
    print("[series]", dict(Counter(r.get("series") for r in rows)), flush=True)
    print("[scan]", dict(Counter(r.get("scan_type") for r in rows)), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Emergent line-scan / TDI camera scraper")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()
    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)
    print(f"[done] {len(rows)} linescan cameras", flush=True)


if __name__ == "__main__":
    main()
