"""
OPT (奥普特) CL1 industrial LINE-SCAN adapter.

Source:
  https://www.optmv.com/product/camera.html
  POST /Ajax/AjaxHandler_OPT.ashx  cmd=xxglq_xjxx_searchlist
  series_ids="(253591)"  → CL1 线阵 only
  (params TDES-encrypted with site Ajax/TDES.js via Node)

Does NOT overwrite area-scan opt_cameras.*.

Usage:
  python -m scrapers.brands.opt.adapter_linescan
  python -m scrapers.brands.opt.adapter_linescan --from-cache
  python -m scrapers.brands.opt.adapter_linescan --curated-only
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from xml.sax.saxutils import escape

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.opt.adapter import (  # noqa: E402
    BASE,
    RAW_DIR,
    CLEAN_DIR,
    DESKTOP,
    ensure_tdes_js,
    map_interface,
    map_color,
    parse_optical,
    post_search,
    tdes_encrypt,  # re-export for diagnostics
)
from scrapers.lib.normalize import parse_resolution_hv  # noqa: E402

CL1_SERIES_IDS = "(253591)"
SOURCE_API = "optmv.com CL1 list API (xxglq_xjxx_searchlist id=253591)"
SOURCE_CURATED = "curated public specs (optmv.com/optmv.net/distributor snippets)"

XLSX_COLS = [
    ("model", "型号"),
    ("brand", "品牌"),
    ("brand_en", "品牌EN"),
    ("series", "系列"),
    ("category", "分类"),
    ("scan_type", "扫描类型"),
    ("product_name", "产品名称"),
    ("sensor", "传感器"),
    ("sensor_raw", "传感器原文"),
    ("res_w", "水平分辨率"),
    ("res_h", "垂直/行数"),
    ("res_text", "分辨率"),
    ("pixel_um", "像元_um"),
    ("optical_format", "光学尺寸"),
    ("color", "颜色"),
    ("color_zh", "彩色黑白"),
    ("line_rate_khz", "行频_kHz"),
    ("line_rate_text", "行频原文"),
    ("interface", "接口"),
    ("lens_mount", "镜头接口"),
    ("url", "产品页"),
    ("status", "数据状态"),
    ("source", "来源"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


# ---------------------------------------------------------------------------
# Curated fallback (used when live API / Node unavailable)
# Specs from optmv.com product pages, optmv.net, official snippets, SIS-TA.
# ---------------------------------------------------------------------------
def curated_rows() -> list[dict[str, Any]]:
    today = date.today().isoformat()
    # (model, res_w, res_h, pixel_um, line_rate_khz, iface_raw, mount, url_hint, remark)
    specs: list[tuple[Any, ...]] = [
        # GigE 2K
        ("OPT-CL1-M2-G3-01", 2048, 1, 14.0, 57.1, "GigE PoE", "M42×1.0", None, None),
        ("OPT-CL1-C2-G3-01", 2048, 3, 14.0, 38.0, "GigE PoE", "M42×1.0", None, "trilinear color"),
        # GigE 4K
        ("OPT-CL1-M4-G3-01", 4096, 1, 7.0, 28.0, "GigE PoE", "M42×1.0", None, None),
        ("OPT-CL1-M4-G3-03", 4096, 1, 7.0, 28.6, "GigE PoE", "M42×1.0",
         "https://www.optmv.com/content/details296_264178.html", None),
        ("OPT-CL1-C4-G3-03", 4096, 3, 7.0, 27.0, "GigE PoE", "M42×1.0",
         "https://www.optmv.com/content/details296_364531.html", "trilinear color"),
        # Camera Link 4K
        ("OPT-CL1-M4-L3-03", 4096, 1, 7.0, 200.0, "Camera Link SDR", "M42×1.0", None, None),
        ("OPT-CL1-M4-L3-04", 4096, 1, 7.0, 200.0, "Camera Link SDR", "M42×1.0", None, None),
        ("OPT-CL1-C4-L3-01", 4096, 3, 7.0, 65.0, "Camera Link SDR", "M42×1.0",
         "https://www.optmv.com/content/details296_364602.html", "trilinear color"),
        # Camera Link 8K
        ("OPT-CL1-M8-L3-01", 8192, 1, 7.0, 100.0, "Camera Link SDR", "M72×0.75", None, None),
        ("OPT-CL1-M8-L3-02", 8192, 1, 7.0, None, "Camera Link SDR", "M72×0.75", None,
         "resolution confirmed; line rate not in public snippet"),
        ("OPT-CL1-C8-L3-01", 8192, 3, 7.0, 33.0, "Camera Link SDR", "M72×0.75", None, "trilinear color"),
        ("OPT-CL1-C8-L-01", 8320, 12, 5.0, 33.0, "Camera Link (SDR)", "M72×0.75", None,
         "4 rows per RGB multi-line color"),
        # Camera Link 16K
        ("OPT-CL1-M16-L-01", 16384, 1, 3.5, 50.0, "Camera Link (SDR)", "M72×0.75", None, None),
        ("OPT-CL1-M16-L3-01", 16384, 1, 3.5, 50.0, "Camera Link SDR", "M72×0.75", None, None),
        ("OPT-CL1-C16-L3-01", 16384, 2, 3.5, 17.0, "Camera Link SDR", "M72×0.75", None, "dual-line color"),
        # 10GigE 4K
        ("OPT-CL1-M4-XG3-01", 4096, 1, 7.0, 200.0, "10 GigE", "M42×1.0", None, None),
        ("OPT-CL1-M4-XG3-02", 4096, 1, 7.0, 200.0, "10 GigE(SFP+)", "M42×1.0", None, None),
        ("OPT-CL1-M4-XG3-03", 4096, 1, 7.0, 200.0, "10 GigE", "M42×1.0", None, None),
        ("OPT-CL1-M4-XG3-05", 4096, 1, 7.0, 200.0, "10 GigE", "M42×1.0", None, None),
        ("OPT-CL1-C4-XG3-01", 4096, 3, 7.0, 96.0, "10 GigE", "M42×1.0",
         "https://www.optmv.com/content/details296_364559.html", "trilinear color"),
        ("OPT-CL1-C4-XG3-02", 4096, 3, 7.0, None, "10 GigE", "M42×1.0", None,
         "listed on distributor; line rate not confirmed"),
        # 10GigE 8K
        ("OPT-CL1-M8-XG3-01", 8192, 1, 7.0, 149.0, "10 GigE", "M72×0.75", None, None),
        ("OPT-CL1-M8-XG3-02", 8192, 1, 7.0, 120.0, "10 GigE(SFP+)", "M72×0.75", None, None),
        ("OPT-CL1-C8-XG3-01", 8192, 3, 7.0, 39.0, "10 GigE", "M72×0.75", None, "trilinear color"),
        ("OPT-CL1-C8-XG3-02", 8192, 3, 7.0, 39.0, "10 GigE(SFP+)", "M72×0.75", None, "trilinear color"),
        # 10GigE 16K
        ("OPT-CL1-M16-XG3-01", 16384, 1, 3.5, 70.0, "10 GigE", "M72×0.75", None, None),
        ("OPT-CL1-M16-XG3-02", 16384, 1, 3.5, 70.0, "10 GigE(SFP+)", "M72×0.75", None, None),
        ("OPT-CL1-M16-XG3-05", 16384, 1, 3.5, 70.0, "10 GigE", "M72×0.75",
         "https://www.optmv.com/content/details296_364557.html", None),
        ("OPT-CL1-C16-XG3-01", 16384, 2, 3.5, 36.0, "10 GigE", "M72×0.75", None, "dual-line color"),
        ("OPT-CL1-C16-XG3-02", 16384, 2, 3.5, 36.0, "10 GigE", "M72×0.75", None, "dual-line color"),
    ]
    out: list[dict[str, Any]] = []
    for model, rw, rh, px, rate, iface_raw, mount, url, remark in specs:
        out.append(
            row_from_parts(
                model=model,
                series_raw="CL1系列工业线阵相机",
                chip="CMOS",
                res_w=rw,
                res_h=rh,
                res_text=f"{rw}x{rh}",
                optical_raw=None,
                rate_raw=f"{rate} kHz" if rate is not None else None,
                iface_raw=iface_raw,
                url=url,
                source=SOURCE_CURATED,
                status="curated_public",
                scraped_at=today,
                pixel_um=px,
                lens_mount=mount,
                remark=remark,
            )
        )
    return out


def category_from_res(res_w: int | None, res_h: int | None, model: str) -> str:
    m = (model or "").upper()
    if re.search(r"16K|M16|C16|16384", m) or (res_w and res_w >= 12000):
        return "16K"
    if re.search(r"8K|M8|C8|8192|8320", m) or (res_w and res_w >= 6000):
        return "8K"
    if re.search(r"4K|M4|C4|4096", m) or (res_w and res_w >= 3000):
        return "4K"
    if re.search(r"2K|M2|C2|2048", m) or (res_w and res_w >= 1000):
        return "2K"
    return "line-scan"


def scan_type_from_row(res_h: int | None, model: str, series_raw: str = "") -> str:
    blob = f"{model} {series_raw}".upper()
    if "TDI" in blob:
        return "TDI"
    if res_h is not None and res_h > 32:
        # multi-line stacks sometimes marketed as TDI; CL1 multi-row color is not TDI
        if "TDI" in blob:
            return "TDI"
    return "line-scan"


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—", "请选择"}:
        return None, s or None
    # kHz preferred; large "fps" values on CL1 list often mean line rate
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|kHz|KHz|KHZ)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1))
    except ValueError:
        return None, s
    unit = (m.group(2) or "").lower().replace(" ", "")
    if unit in {"", "khz"} or "k" in unit:
        # bare number on CL1 list is usually kHz already (e.g. 28.6)
        if unit == "" and val > 1000:
            val = val / 1000.0
        return val, s
    if unit == "hz" and val >= 1000:
        return val / 1000.0, s
    return val, s


def row_from_parts(
    *,
    model: str,
    series_raw: str,
    chip: str | None,
    res_w: int | None,
    res_h: int | None,
    res_text: str | None,
    optical_raw: str | None,
    rate_raw: str | None,
    iface_raw: str | None,
    url: str | None,
    source: str,
    status: str,
    scraped_at: str,
    pixel_um: float | None = None,
    lens_mount: str | None = None,
    remark: str | None = None,
) -> dict[str, Any]:
    model = model.strip()
    series = "CL1"
    if res_h is None and res_w is not None:
        res_h = 1
    if res_w is not None and res_h is not None and not res_text:
        res_text = f"{res_w}x{res_h}"
    color, color_zh = map_color(model, series)
    rate_khz, rate_text = parse_line_rate(rate_raw)
    iface = map_interface(iface_raw)
    optical = parse_optical(optical_raw) if optical_raw else None
    sensor = None
    sensor_raw = chip or None
    if chip and chip.upper() not in {"CMOS", "线阵", "LINE"}:
        sensor = chip
    cat = category_from_res(res_w, res_h, model)
    st = scan_type_from_row(res_h, model, series_raw)
    return {
        "model": model,
        "brand": "OPT",
        "brand_en": "OPT",
        "series": series,
        "category": cat,
        "scan_type": st,
        "product_name": series_raw or model,
        "sensor": sensor,
        "sensor_raw": sensor_raw,
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel_um,
        "optical_format": optical,
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": rate_khz,
        "line_rate_text": rate_text,
        "interface": iface,
        "lens_mount": lens_mount,
        "url": url,
        "status": status,
        "source": source,
        "scraped_at": scraped_at,
        "remark": remark,
    }


def parse_list_html(html: str) -> list[dict[str, Any]]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup("<table>" + html + "</table>", "html.parser")
    out: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for tr in soup.find_all("tr"):
        cells: dict[str, str] = {}
        url = None
        for td in tr.find_all("td"):
            key = (td.get("data-title") or "").strip()
            val = td.get_text(" ", strip=True)
            a = td.find("a", href=True)
            if a:
                url = urljoin(BASE, a["href"])
                if not val:
                    val = a.get_text(" ", strip=True)
            if key:
                cells[key] = val
        model = cells.get("型号") or ""
        if not model or not re.search(r"OPT-CL1|OPT-", model, re.I):
            continue
        # keep CL1 only
        series_raw = cells.get("系列") or ""
        if "CL1" not in (series_raw + model).upper() and "线阵" not in series_raw:
            if not re.search(r"OPT-CL1", model, re.I):
                continue

        res_raw = cells.get("分辨率") or ""
        res_w = res_h = res_text = None
        if res_raw:
            res_w, res_h, res_text = parse_resolution_hv(
                res_raw.replace("×", "x").replace("*", "x").replace(",", "")
            )
        if res_w is not None and res_h is None:
            res_h = 1
            res_text = f"{res_w}x1"

        # CL1 list may use 行频 or reuse 帧率（fps） for line rate (kHz)
        rate_raw = (
            cells.get("行频")
            or cells.get("行频（kHz）")
            or cells.get("行频（KHz）")
            or cells.get("帧率（fps）")
            or cells.get("帧率")
            or ""
        )
        optical_raw = cells.get("芯片尺寸") or ""
        iface_raw = cells.get("数据接口") or ""
        chip = cells.get("芯片") or ""

        out.append(
            row_from_parts(
                model=model,
                series_raw=series_raw or "CL1系列工业线阵相机",
                chip=chip,
                res_w=res_w,
                res_h=res_h,
                res_text=res_text,
                optical_raw=optical_raw,
                rate_raw=rate_raw,
                iface_raw=iface_raw,
                url=url,
                source=SOURCE_API,
                status="online_list",
                scraped_at=today,
            )
        )
    return out


def fetch_all(from_cache: bool = False, delay: float = 0.25) -> tuple[list[dict[str, Any]], bool]:
    """Return (rows, live_api_ok)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_pages = sorted(RAW_DIR.glob("list_cl1_page_*.html"))
    if not cache_pages:
        curated_html = RAW_DIR / "list_cl1_page_curated.html"
        if curated_html.exists():
            cache_pages = [curated_html]
    if from_cache and cache_pages:
        rows: list[dict[str, Any]] = []
        for p in cache_pages:
            rows.extend(parse_list_html(p.read_text(encoding="utf-8", errors="replace")))
        print(f"[cache] cl1 pages={len(cache_pages)} rows={len(rows)}", flush=True)
        if rows:
            # curated html is not live API
            live = all("curated" not in p.name for p in cache_pages)
            return rows, live

    try:
        ensure_tdes_js()
        # smoke encrypt
        _ = tdes_encrypt("1")
    except Exception as e:
        print(f"[api] TDES/Node unavailable: {e}", flush=True)
        return [], False

    rows = []
    live_ok = False
    for page in range(1, 40):
        print(f"[list] CL1 page {page}", flush=True)
        try:
            lst, page_html = post_search(page, series_ids=CL1_SERIES_IDS)
        except Exception as e:
            print(f"  post fail: {e}", flush=True)
            break
        if not lst or ("OPT-" not in lst and "型号" not in lst):
            print("  empty/stop", flush=True)
            break
        live_ok = True
        (RAW_DIR / f"list_cl1_page_{page}.html").write_text(
            lst, encoding="utf-8", errors="replace"
        )
        part = parse_list_html(lst)
        print(f"  rows={len(part)}", flush=True)
        rows.extend(part)
        if len(part) < 5:
            break
        pages = re.findall(r"\((\d+)\)", page_html or "")
        if pages:
            try:
                maxp = max(int(x) for x in pages if x.isdigit())
                if page >= maxp:
                    break
            except ValueError:
                pass
        if delay:
            time.sleep(delay)

    if rows:
        (RAW_DIR / "list_cl1_all_rows.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return rows, live_ok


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
                for f in (
                    "res_w",
                    "line_rate_khz",
                    "interface",
                    "color",
                    "pixel_um",
                    "lens_mount",
                    "url",
                )
                if x.get(f) not in (None, "")
            )

        # prefer online_list over curated when both present
        prio = {"online_list": 2, "curated_public": 1}
        if prio.get(r.get("status") or "", 0) > prio.get(prev.get("status") or "", 0):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        elif score(r) >= score(prev):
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


def merge_curated_enrich(api_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fill pixel_um / lens_mount / missing rates from curated when API list is sparse."""
    by_model = {
        re.sub(r"\s+", "", (r.get("model") or "").upper()): r for r in curated_rows()
    }
    for r in api_rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        c = by_model.get(key)
        if not c:
            continue
        for f in ("pixel_um", "lens_mount", "line_rate_khz", "line_rate_text", "res_h"):
            if r.get(f) in (None, "") and c.get(f) not in (None, ""):
                r[f] = c[f]
        if r.get("res_h") is None and r.get("res_w"):
            r["res_h"] = 1
            r["res_text"] = f"{r['res_w']}x1"
    return api_rows


def _col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell_xml(ref: str, value: Any) -> str:
    if value is None or value == "":
        return f'<c r="{ref}"/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    t = escape(str(value))
    return f'<c r="{ref}" t="inlineStr"><is><t>{t}</t></is></c>'


def write_xlsx_stdlib(path: Path, rows: list[dict[str, Any]], sheet_name: str = "OPT线阵") -> None:
    """OOXML xlsx via zipfile (no openpyxl required)."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    cells = []
    for ci, (_, title) in enumerate(XLSX_COLS, 1):
        cells.append(_cell_xml(f"{_col_letter(ci)}1", title))
    parts.append(f'<row r="1">{"".join(cells)}</row>')
    for ri, row in enumerate(rows, 2):
        cells = []
        for ci, (key, _) in enumerate(XLSX_COLS, 1):
            cells.append(_cell_xml(f"{_col_letter(ci)}{ri}", row.get(key)))
        parts.append(f'<row r="{ri}">{"".join(cells)}</row>')
    parts.append("</sheetData></worksheet>")
    sheet_xml = "".join(parts)

    # summary sheet
    series_c = Counter(r.get("series") for r in rows)
    iface_c = Counter(r.get("interface") for r in rows)
    cat_c = Counter(r.get("category") for r in rows)
    sum_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
        f'<row r="1">{_cell_xml("A1", "OPT 奥普特 — CL1 工业线阵相机")}</row>',
        f'<row r="2">{_cell_xml("A2", f"机型数量(去重): {len(rows)}")}</row>',
        f'<row r="3">{_cell_xml("A3", f"有分辨率: {sum(1 for r in rows if r.get("res_w"))}")}</row>',
        f'<row r="4">{_cell_xml("A4", f"有接口: {sum(1 for r in rows if r.get("interface"))}")}</row>',
        f'<row r="5">{_cell_xml("A5", f"有行频: {sum(1 for r in rows if r.get("line_rate_khz") is not None)}")}</row>',
        f'<row r="6">{_cell_xml("A6", "数据来源: optmv.com CL1 (series 253591) / curated fallback")}</row>',
        f'<row r="8">{_cell_xml("A8", "系列分布")}</row>',
    ]
    ri = 9
    for k, v in series_c.most_common():
        sum_parts.append(
            f'<row r="{ri}">{_cell_xml(f"A{ri}", k)}{_cell_xml(f"B{ri}", v)}</row>'
        )
        ri += 1
    ri += 1
    sum_parts.append(f'<row r="{ri}">{_cell_xml(f"A{ri}", "接口分布")}</row>')
    ri += 1
    for k, v in iface_c.most_common():
        sum_parts.append(
            f'<row r="{ri}">{_cell_xml(f"A{ri}", k)}{_cell_xml(f"B{ri}", v)}</row>'
        )
        ri += 1
    ri += 1
    sum_parts.append(f'<row r="{ri}">{_cell_xml(f"A{ri}", "分辨率带分布")}</row>')
    ri += 1
    for k, v in cat_c.most_common():
        sum_parts.append(
            f'<row r="{ri}">{_cell_xml(f"A{ri}", k)}{_cell_xml(f"B{ri}", v)}</row>'
        )
        ri += 1
    sum_parts.append("</sheetData></worksheet>")
    sum_xml = "".join(sum_parts)

    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>
"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
"""
    wb = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="{escape(sheet_name)}" sheetId="1" r:id="rId1"/>
    <sheet name="汇总" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>
"""
    wb_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
</Relationships>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        z.writestr("xl/worksheets/sheet2.xml", sum_xml)
    print(f"[out] {path}", flush=True)


def write_xlsx_openpyxl(rows: list[dict[str, Any]]) -> bool:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        return False

    wb = Workbook()
    ws = wb.active
    ws.title = "OPT线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for c, (_, lab) in enumerate(XLSX_COLS, 1):
        cell = ws.cell(1, c, lab)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for ri, row in enumerate(rows, 2):
        for c, (k, _) in enumerate(XLSX_COLS, 1):
            cell = ws.cell(ri, c, row.get(k))
            cell.border = thin
    ws.auto_filter.ref = f"A1:{get_column_letter(len(XLSX_COLS))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(XLSX_COLS) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["U"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "OPT 奥普特 — CL1 工业线阵相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A5"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A6"] = "数据来源: https://www.optmv.com (CL1 series 253591)"
    ws2["A8"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 9):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D8"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 9):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G8"] = "分辨率带"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 9):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "opt_linescan_cameras.xlsx"
    out2 = DESKTOP / "OPT_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "OPT_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)
    return True


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(
        rows,
        key=lambda r: (
            r.get("category") or "",
            r.get("interface") or "",
            r.get("model") or "",
        ),
    )
    jpath = CLEAN_DIR / "opt_linescan_cameras.json"
    cpath = CLEAN_DIR / "opt_linescan_cameras.csv"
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

    (RAW_DIR / "import_meta_linescan.json").write_text(
        json.dumps(
            {
                "brand": "OPT",
                "series": "CL1",
                "count": len(rows),
                "source": rows[0]["source"] if rows else None,
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    if not write_xlsx_openpyxl(rows):
        write_xlsx_stdlib(CLEAN_DIR / "opt_linescan_cameras.xlsx", rows)
        try:
            write_xlsx_stdlib(DESKTOP / "OPT_线阵相机列表.xlsx", rows)
        except Exception as e:
            print(f"[warn] desktop xlsx: {e}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="OPT CL1 line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--curated-only", action="store_true")
    ap.add_argument("--delay", type=float, default=0.25)
    args = ap.parse_args()

    live_ok = False
    if args.curated_only:
        rows = curated_rows()
        print(f"[curated-only] n={len(rows)}", flush=True)
    else:
        rows, live_ok = fetch_all(from_cache=args.from_cache, delay=args.delay)
        if rows:
            rows = merge_curated_enrich(rows)
        if not rows:
            print("[fallback] using curated public CL1 models", flush=True)
            rows = curated_rows()
            live_ok = False

    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} live_api={live_ok} "
        f"res={sum(1 for r in rows if r.get('res_w'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))} "
        f"rate={sum(1 for r in rows if r.get('line_rate_khz') is not None)} "
        f"color={sum(1 for r in rows if r.get('color'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[cat]", Counter(r.get("category") for r in rows).most_common(), flush=True)
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)
    print(f"[done] live_api_worked={live_ok}", flush=True)


if __name__ == "__main__":
    main()
