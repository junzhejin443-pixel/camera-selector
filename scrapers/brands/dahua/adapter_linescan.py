"""
Dahua / iRAYPLE (华睿) line-scan camera adapter.

Brand site: https://www.irayple.com
List: /api/cn/vision/productListNew?id=115  (线阵相机)
  fields: 分辨率 / 行频 / 接口 / 像元 / 黑白彩色

Does NOT overwrite area-scan dahua_cameras.*.

Usage:
  python -m scrapers.brands.dahua.adapter_linescan
  python -m scrapers.brands.dahua.adapter_linescan --from-cache
  python -m scrapers.brands.dahua.adapter_linescan --nav-id 117  # L系列 only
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_interface,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.dahua.adapter import (  # noqa: E402
    build_field_map,
    color_from_cn,
    color_from_model,
    pick_item,
)

BASE = "https://www.irayple.com"
LIST_URL = f"{BASE}/api/cn/vision/productListNew"
CHILD_URL = f"{BASE}/api/cn/vision/childClassification"
LINE_NAV_ID = "115"  # 线阵相机

RAW_DIR = _ROOT / "storage" / "raw" / "dahua"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{BASE}/cn/product/vision?id=9&navId=115",
    }
)


def series_from_model(model: str) -> str:
    m = (model or "").strip().upper()
    if m.startswith("MV-L") or m.startswith("MVL"):
        return "MV-L"  # multi-line / TDI high-end
    if m.startswith("L5") or re.match(r"^L\d", m):
        # L5027 / L5047 / L5082 / L516x …
        m2 = re.match(r"(L\d+)", m)
        return m2.group(1) if m2 else "L"
    if m.startswith("DH-") or m.startswith("VDF"):
        return "其它"
    pref = re.match(r"([A-Z]+)", m)
    return pref.group(1) if pref else "线阵"


def category_from_res(res_w: int | None, res_h: int | None, model: str) -> str:
    m = (model or "").upper()
    # multi-line TDI stages (e.g. 16384x256)
    if res_h and 2 < res_h <= 512:
        base = "TDI"
    else:
        base = ""
    if re.search(r"16K|L516|16384|MV-L16", m) or (res_w and res_w >= 12000):
        return f"{base+'-' if base else ''}16K".lstrip("-") if not base else f"TDI-16K"
    if re.search(r"8K|L508|8192|MV-L08", m) or (res_w and res_w >= 6000):
        return f"TDI-8K" if base else "8K"
    if re.search(r"4K|L504|4096", m) or (res_w and res_w >= 3000):
        return f"TDI-4K" if base else "4K"
    if re.search(r"2K|L502|2048", m) or (res_w and res_w >= 1000):
        return f"TDI-2K" if base else "2K"
    return "线阵"


def is_likely_line_scan(res_w: int | None, res_h: int | None, model: str) -> bool:
    """Drop area-like mislistings (e.g. 9000x20000) under line-scan nav."""
    m = (model or "").upper()
    if m.startswith("L") or m.startswith("MV-L"):
        return True
    if res_h is not None and res_w is not None:
        # classic line: h==1 or small TDI stack
        if res_h <= 512 and res_w >= 512:
            return True
        # area-like
        if res_h > 1000 and res_w > 1000:
            return False
    return True


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—"}:
        return None, s
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "hz" and val >= 1000:
        val = val / 1000.0
    return val, s


def parse_pixel_line(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("×", "x").replace("*", "x")
    m = re.search(r"([\d.]+)\s*(?:μm|um|µm)?\s*x", s, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return parse_pixel_um(raw)


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    first = re.split(r"[,，/]", s)[0].strip()
    low = first.lower().replace(" ", "")
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "cxp" in low or "coax" in low:
        return "CXP"
    if "qsfp" in low or "100g" in low:
        return "QSFP28"
    if "10g" in low or "10gige" in low:
        return "10GigE"
    if "5g" in low and "gige" in low:
        return "5GigE"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "camera link" in first.lower() or low in {"cl", "cameralink"}:
        return "CL"
    if "usb3" in low:
        return "USB3"
    return normalize_interface(first) or first


def map_product(
    prod: dict[str, Any],
    fmap: dict[str, str],
    series_hint: str | None,
    scraped_at: str,
    nav_id: str,
) -> dict[str, Any] | None:
    model = (prod.get("model") or "").strip()
    if not model:
        return None
    # skip pure accessories / vehicle-only oddballs if name indicates
    name = (prod.get("name") or prod.get("title") or "") + ""
    item = prod.get("item") or {}

    res_raw = pick_item(item, fmap, "分辨率")
    rate_raw = pick_item(item, fmap, "行频", "最大行频")
    iface = pick_item(item, fmap, "接口", "数据接口")
    pixel = pick_item(item, fmap, "像元", "像元尺寸")
    color_cn = pick_item(item, fmap, "黑白/彩色", "颜色")
    sensor = pick_item(item, fmap, "传感器", "传感器型号")

    res_w, res_h, res_text = parse_resolution_hv(
        str(res_raw).replace("×", "x") if res_raw else None
    )
    if not is_likely_line_scan(res_w, res_h, model):
        return None

    line_rate_khz, line_rate_text = parse_line_rate(str(rate_raw) if rate_raw else None)
    color = color_from_cn(color_cn) or color_from_model(model)
    series = series_from_model(model) or series_hint or "L"
    cat = category_from_res(res_w, res_h, model)
    scan_type = "TDI" if (res_h and res_h > 1) or series == "MV-L" else "line-scan"

    pid = prod.get("id")
    return {
        "model": model,
        "brand": "大华/华睿",
        "brand_en": "iRAYPLE",
        "series": series,
        "category": cat,
        "scan_type": scan_type,
        "product_id": pid,
        "product_name": name or model,
        "sensor": (sensor or "").strip() or None,
        "sensor_raw": (sensor or "").strip() or None,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": parse_pixel_line(str(pixel) if pixel else None),
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": (
            "黑白"
            if color == "Mono"
            else ("彩色" if color == "Color" else (color_cn if color_cn else None))
        ),
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": map_interface(str(iface) if iface else None),
        "lens_mount": None,
        "listing": prod.get("listing"),
        "url": f"{BASE}/cn/product/vision/detail?id={pid}" if pid else None,
        "docs_url": None,
        "source": f"irayple.com/productListNew?id={nav_id}",
        "status": "list_only",
        "scraped_at": scraped_at,
        "remark": "列表无芯片PN" if not sensor else None,
        "module_id": nav_id,
    }


def fetch_page(nav_id: str, page: int) -> dict[str, Any]:
    url = f"{LIST_URL}?id={nav_id}&attr=&page={page}&type="
    r = SESSION.get(url, timeout=60)
    r.raise_for_status()
    return r.json()


def fetch_all(nav_id: str, max_pages: int | None, sleep_s: float) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    first = fetch_page(nav_id, 1)
    payload = first.get("data") or {}
    total_page = int(payload.get("totalPage") or 1)
    count = payload.get("count")
    if max_pages is not None:
        total_page = min(total_page, max_pages)
    fmap = build_field_map(payload.get("list_show") or [])
    print(f"[list] nav={nav_id} count={count} pages={total_page} fields={fmap}", flush=True)

    series_hint = "L系列"
    try:
        children = SESSION.get(f"{CHILD_URL}?id={nav_id}", timeout=60).json().get("data") or []
        print(
            "[series]",
            [(c.get("nav_id"), c.get("nav_name")) for c in children],
            flush=True,
        )
        for c in children:
            if "线阵" in (c.get("nav_name") or ""):
                series_hint = c.get("nav_name") or series_hint
    except Exception as e:
        print("[series] skip", e, flush=True)

    rows: list[dict[str, Any]] = []
    for page in range(1, total_page + 1):
        data = first if page == 1 else fetch_page(nav_id, page)
        (RAW_DIR / f"list_{nav_id}_p{page:03d}.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        payload = data.get("data") or {}
        if page > 1:
            fmap = build_field_map(payload.get("list_show") or []) or fmap
        lst = payload.get("list") or []
        for prod in lst:
            row = map_product(prod, fmap, series_hint, scraped_at, nav_id)
            if row:
                # drop 车检器 if mixed into 115 and model not L*
                m = (row.get("model") or "").upper()
                if nav_id == "115" and not m.startswith("L"):
                    # keep but tag
                    if "车" in (row.get("product_name") or ""):
                        row["category"] = "车检器"
                        row["scan_type"] = "other"
                rows.append(row)
        print(f"[list] page {page}/{total_page} +{len(lst)} cum={len(rows)}", flush=True)
        if page < total_page:
            time.sleep(sleep_s)
    return rows


def load_from_cache(nav_id: str) -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    paths = sorted(RAW_DIR.glob(f"list_{nav_id}_p*.json"))
    if not paths:
        raise FileNotFoundError(f"no cache list_{nav_id}_p*.json")
    rows: list[dict[str, Any]] = []
    fmap: dict[str, str] = {}
    for p in paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        payload = data.get("data") or {}
        fmap = build_field_map(payload.get("list_show") or []) or fmap
        for prod in payload.get("list") or []:
            row = map_product(prod, fmap, "L系列", scraped_at, nav_id)
            if row:
                rows.append(row)
    print(f"[cache] pages={len(paths)} rows={len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dups = 0
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        out.append(r)
    if dups:
        print(f"[dedupe] dropped {dups} → {len(out)}", flush=True)
    out.sort(key=lambda x: (x.get("category") or "", x.get("model") or ""))
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "dahua_linescan_cameras.json"
    cpath = CLEAN_DIR / "dahua_linescan_cameras.csv"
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
                "brand": "大华/华睿",
                "brand_en": "iRAYPLE",
                "category": "line-scan",
                "count": len(rows),
                "source": "irayple.com productListNew id=115",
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
            write_chips(build_index(with_s), prefix="dahua_linescan_sensors")
        else:
            print("[chip] no sensor PN — skip", flush=True)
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
        ("res_h", "垂直(线)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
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
    ws.title = "大华线阵"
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
    ws.column_dimensions["A"].width = 18

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "大华/华睿(iRAYPLE) — L 系列工业线阵"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = "数据来源: irayple.com productListNew?id=115"
    ws2["A9"] = "面阵请用 scrapers.brands.dahua.adapter (id=106)"
    ws2["A11"] = "分类分布"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J11"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 12):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "dahua_linescan_cameras.xlsx"
    out2 = DESKTOP / "大华_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "大华_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="iRAYPLE/Dahua line-scan adapter")
    ap.add_argument("--nav-id", default=LINE_NAV_ID, help="115=线阵, 117=L系列")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--sleep", type=float, default=0.3)
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache(args.nav_id)
    else:
        rows = fetch_all(args.nav_id, args.max_pages, args.sleep)
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "dahua_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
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
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
