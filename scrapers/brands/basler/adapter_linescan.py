"""
Basler line-scan camera adapter (racer / racer 2 / racer 2 TDI).

Magento list API: category_id=194 (~27 models)
  attributes: sensor_resolution_k, cameradata_linerate, interface, sensorname

Optional: docs.baslerweb.com enrichment.

Usage:
  python -m scrapers.brands.basler.adapter_linescan
  python -m scrapers.brands.basler.adapter_linescan --from-cache
  python -m scrapers.brands.basler.adapter_linescan --max-enrich 10
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.parse
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.basler_model import parse_basler_color  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_interface,
    normalize_shutter,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.basler.adapter import (  # noqa: E402
    DOCS_URL,
    LIST_URL,
    SHOP_URL,
    _attr_map,
    enrich_from_docs,
    fetch_list_page,
)

STORE = "emea_en"
LOCALE = "en"
LINE_CATEGORY_ID = "194"

RAW_DIR = _ROOT / "storage" / "raw" / "basler"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json,text/html,*/*",
    }
)


def series_from_model(model: str) -> str:
    m = (model or "").strip()
    if re.match(r"^r2T", m, re.I):
        return "racer 2 TDI"
    if re.match(r"^r2L", m, re.I):
        return "racer 2"
    if re.match(r"^raL", m, re.I):
        return "racer"
    if re.match(r"^r2", m, re.I):
        return "racer 2"
    return "line-scan"


def parse_k_resolution(raw: str | None, model: str) -> tuple[int | None, str | None]:
    """sensor_resolution_k like '16 k' / '8 k' or from model r2L16384 / raL4096."""
    if raw:
        s = str(raw).strip()
        m = re.search(r"([\d.]+)\s*k", s, re.I)
        if m:
            n = float(m.group(1))
            if n in {2, 4, 6, 8, 12, 16}:
                # 6k special (6144)
                if n == 6:
                    return 6144, s
                if n == 12:
                    return 12288, s
                return int(n * 1024), s
            return int(round(n * 1000)), s
        m2 = re.search(r"(\d{3,6})", s.replace(",", ""))
        if m2:
            return int(m2.group(1)), s
    mu = (model or "")
    m3 = re.search(r"(?:r2[TL]|raL)(\d{4,5})", mu, re.I)
    if m3:
        return int(m3.group(1)), m3.group(1)
    return None, None


def parse_line_rate(raw: str | None, headline: str | None = None) -> tuple[float | None, str | None]:
    for src in (raw, headline):
        if not src:
            continue
        s = str(src).strip()
        m = re.search(r"([\d.]+)\s*k\s*hz", s, re.I)
        if m:
            try:
                return float(m.group(1)), s if src == raw else m.group(0)
            except ValueError:
                pass
        m2 = re.search(r"up to\s+([\d.]+)\s*k\s*hz|line rate of up to\s+([\d.]+)\s*k", s, re.I)
        if m2:
            val = m2.group(1) or m2.group(2)
            try:
                return float(val), m2.group(0)
            except ValueError:
                pass
    if raw:
        return None, str(raw)
    return None, None


def parse_pixel_from_headline(headline: str | None) -> float | None:
    if not headline:
        return None
    s = (
        str(headline)
        .replace("µ", "u")
        .replace("μ", "u")
        .replace("μm", "um")
        .replace("µm", "um")
    )
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*um\s*[×x]\s*(\d+(?:\.\d+)?)\s*um",
        s,
        re.I,
    )
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*um\s*(?:pixel|×|x)", s, re.I)
    if m2:
        try:
            return float(m2.group(1))
        except ValueError:
            pass
    m3 = re.search(r"(\d+(?:\.\d+)?)\s*um", s, re.I)
    if m3:
        try:
            return float(m3.group(1))
        except ValueError:
            pass
    return None


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    low = s.lower().replace(" ", "")
    if "cof" in low or "coaxpress-over-fiber" in low or "over-fiber" in low:
        return "CXP-over-Fiber"
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "5gige" in low or "5gig" in low:
        return "5GigE"
    if "10gige" in low or "10gig" in low:
        return "10GigE"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "cameralink" in low or "camera link" in s.lower():
        return "CL"
    if "usb3" in low:
        return "USB3"
    return normalize_interface(s) or s[:40]


def category_from_res(res_w: int | None, model: str) -> str:
    m = (model or "").upper()
    if re.match(r"^R2T", m):
        if res_w and res_w >= 12000:
            return "TDI-16K"
        return "TDI"
    if res_w and res_w >= 12000:
        return "16K"
    if res_w and res_w >= 10000:
        return "12K"
    if res_w and res_w >= 6000:
        return "8K"
    if res_w and res_w >= 5000:
        return "6K"
    if res_w and res_w >= 3000:
        return "4K"
    if res_w and res_w >= 1000:
        return "2K"
    return "线阵"


def map_list_item(item: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    attrs = _attr_map(item)
    model = (item.get("name") or "").strip()
    url_key = item.get("url_key") or model.lower()
    headline = attrs.get("seo_headline") or ""

    res_w, res_label = parse_k_resolution(attrs.get("sensor_resolution_k"), model)
    line_rate_khz, line_rate_text = parse_line_rate(
        attrs.get("cameradata_linerate"), headline
    )
    # TDI stages from headline e.g. "256 TDI stages"
    tdi_stages = None
    m_tdi = re.search(r"(\d+)\s*TDI\s*stages?", headline, re.I)
    if m_tdi:
        try:
            tdi_stages = int(m_tdi.group(1))
        except ValueError:
            pass

    res_h = tdi_stages if tdi_stages else 1
    res_text = None
    if res_w:
        res_text = f"{res_w}x{res_h}" if res_h and res_h > 1 else (res_label or str(res_w))

    color = parse_basler_color(model)
    if not color:
        hl = headline.lower()
        if "mono" in hl:
            color = "Mono"
        elif "color" in hl:
            color = "Color"
    # model suffix km/cm mono, kc/cc color for racer
    if not color:
        mu = model.lower()
        if re.search(r"[kg]m$", mu) or re.search(r"cm$", mu):
            color = "Mono"
        elif re.search(r"[kg]c$", mu) or re.search(r"cc$", mu):
            color = "Color"

    pixel = parse_pixel_from_headline(headline)
    sensor = attrs.get("sensorname")
    if pixel is None and sensor:
        # e.g. DR-4k-7 → 7 µm; known Gpixel line sensors
        m_dr = re.search(r"DR-[\d.]+k-([\d.]+)", str(sensor), re.I)
        if m_dr:
            try:
                pixel = float(m_dr.group(1))
            except ValueError:
                pass
        known_px = {
            "GL3504": 3.5,
            "GL3516": 3.5,
            "GL7008": 7.0,
            "GLT5016BSI": 5.0,
            "GMAX0505": 2.5,
        }
        if pixel is None:
            for k, v in known_px.items():
                if k.upper() in str(sensor).upper():
                    pixel = v
                    break
    series = series_from_model(model)
    scan_type = "TDI" if series == "racer 2 TDI" or tdi_stages else "line-scan"
    cat = category_from_res(res_w, model)

    return {
        "model": model,
        "brand": "Basler",
        "brand_en": "Basler",
        "sku": item.get("sku"),
        "series": series,
        "category": cat,
        "scan_type": scan_type,
        "sensor": sensor,
        "sensor_raw": sensor,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": attrs.get("sensorsize_optical"),
        "shutter": None,
        "color": normalize_color(color) if color else None,
        "color_zh": (
            "黑白" if color == "Mono" else ("彩色" if color == "Color" else None)
        ),
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text or attrs.get("cameradata_linerate"),
        "interface": map_interface(attrs.get("interface")),
        "lens_mount": None,
        "url": SHOP_URL.format(url_key=url_key),
        "docs_url": DOCS_URL.format(model=model.lower()),
        "source": "baslerweb.com/api/magento/products category_id=194",
        "status": "list_only",
        "scraped_at": scraped_at,
        "remark": (headline[:300] if headline else None),
        "tdi_stages": tdi_stages,
    }


def fetch_all_list(
    category_id: str = LINE_CATEGORY_ID,
    max_pages: int | None = None,
    sleep_s: float = 0.35,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    first = fetch_list_page(category_id, 1)
    total_pages = int((first.get("page_info") or {}).get("total_pages") or 1)
    total_count = first.get("total_count")
    if max_pages is not None:
        total_pages = min(total_pages, max_pages)
    print(
        f"[list] category={category_id} total_count={total_count} pages={total_pages}",
        flush=True,
    )

    items: list[dict[str, Any]] = []
    for page in range(1, total_pages + 1):
        data = first if page == 1 else fetch_list_page(category_id, page)
        (RAW_DIR / f"line_list_p{page:03d}.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        batch = data.get("items") or []
        items.extend(batch)
        print(f"[list] page {page}/{total_pages} +{len(batch)} cum={len(items)}", flush=True)
        if page < total_pages:
            time.sleep(sleep_s)
    (RAW_DIR / "line_all_items.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return items


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "line_all_items.json"
    if path.exists():
        items = json.loads(path.read_text(encoding="utf-8"))
    else:
        items = []
        for p in sorted(RAW_DIR.glob("line_list_p*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            items.extend(data.get("items") or [])
    rows = [map_list_item(it, scraped_at) for it in items]
    print(f"[cache] items={len(items)} rows={len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for r in rows:
        m = (r.get("model") or "").strip()
        if not m or m in seen:
            continue
        seen.add(m)
        out.append(r)
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "basler_linescan_cameras.json"
    cpath = CLEAN_DIR / "basler_linescan_cameras.csv"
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
                "brand": "Basler",
                "category": "line-scan",
                "count": len(rows),
                "category_id": LINE_CATEGORY_ID,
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
            write_chips(build_index(with_s), prefix="basler_linescan_sensors")
        else:
            print("[chip] no sensor — skip", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("sensor", "传感器"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线/TDI)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("tdi_stages", "TDI级数"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("docs_url", "文档页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Basler线阵"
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
    ws.column_dimensions["A"].width = 20

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Basler — 线阵 racer / racer 2 / racer 2 TDI（category_id=194）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A9"] = "数据来源: baslerweb.com Magento products category_id=194"
    ws2["A10"] = "面阵请用 scrapers.brands.basler.adapter (category_id=185)"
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

    out1 = CLEAN_DIR / "basler_linescan_cameras.xlsx"
    out2 = DESKTOP / "Basler_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Basler_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Basler line-scan scraper")
    ap.add_argument("--category-id", default=LINE_CATEGORY_ID)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--max-enrich", type=int, default=0, help="docs enrich first N")
    ap.add_argument("--list-sleep", type=float, default=0.35)
    ap.add_argument("--enrich-sleep", type=float, default=1.0)
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    scraped_at = date.today().isoformat()
    if args.from_cache:
        rows = load_from_cache()
    else:
        raw_items = fetch_all_list(
            args.category_id, max_pages=args.max_pages, sleep_s=args.list_sleep
        )
        rows = [map_list_item(it, scraped_at) for it in raw_items]

    if args.max_enrich > 0:
        n = min(args.max_enrich, len(rows))
        print(f"[enrich] docs for first {n}…", flush=True)
        for i in range(n):
            print(f"[enrich] {i + 1}/{n} {rows[i]['model']}", flush=True)
            # enrich_from_docs may set fps wrongly; re-apply line fields after
            lr_khz, lr_txt = rows[i].get("line_rate_khz"), rows[i].get("line_rate_text")
            scan, cat = rows[i].get("scan_type"), rows[i].get("category")
            tdi = rows[i].get("tdi_stages")
            rows[i] = enrich_from_docs(rows[i], sleep_s=args.enrich_sleep)
            rows[i]["line_rate_khz"] = rows[i].get("line_rate_khz") or lr_khz
            rows[i]["line_rate_text"] = rows[i].get("line_rate_text") or lr_txt
            rows[i]["scan_type"] = scan
            rows[i]["category"] = cat
            rows[i]["tdi_stages"] = tdi
            rows[i]["fps"] = None  # line scan

    write_outputs(rows)
    clean = json.loads(
        (CLEAN_DIR / "basler_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print("[summary] scan_type", Counter(r.get("scan_type") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))}",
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
