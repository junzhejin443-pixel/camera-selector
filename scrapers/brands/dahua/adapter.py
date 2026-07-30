"""
Dahua / iRAYPLE (华睿) area-scan camera adapter.

Brand site: https://www.irayple.com
List: /api/cn/vision/productListNew?id=106 (面阵相机)

Usage:
  python -m scrapers.brands.dahua.adapter
  python -m scrapers.brands.dahua.adapter --max-pages 2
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
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.irayple.com"
LIST_URL = f"{BASE}/api/cn/vision/productListNew"
CHILD_URL = f"{BASE}/api/cn/vision/childClassification"
AREA_NAV_ID = "106"  # 面阵相机

RAW_DIR = _ROOT / "storage" / "raw" / "dahua"
CLEAN_DIR = _ROOT / "storage" / "clean"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{BASE}/cn/product/vision?id=9&navId=106",
    }
)

# model prefix → series
SERIES_RULES = [
    (r"^AH", "APro"),
    (r"^AE", "AE"),
    (r"^AX", "AX"),
    (r"^AB", "AB"),
    (r"^AHS", "APro"),
    (r"^A7", "A"),
    (r"^A5", "A"),
    (r"^A3", "A"),
    (r"^A2", "A"),
    (r"^A0", "A"),
    (r"^A", "A"),
]


def series_from_model(model: str) -> str | None:
    m = (model or "").strip().upper()
    for pat, series in SERIES_RULES:
        if re.match(pat, m):
            return series
    return None


def color_from_model(model: str) -> str | None:
    """iRAYPLE: …MG/MU/MK… mono, …CG/CU/CK… color."""
    m = (model or "").upper()
    # take last color+interface token
    tokens = re.findall(r"([MC])([GUKTCLX])", m)
    if tokens:
        return "Mono" if tokens[-1][0] == "M" else "Color"
    if "黑白" in (model or ""):
        return "Mono"
    if "彩色" in (model or ""):
        return "Color"
    return None


def color_from_cn(v: str | None) -> str | None:
    if not v:
        return None
    if "黑白" in v:
        return "Mono"
    if "彩色" in v:
        return "Color"
    if "近红外" in v or "NIR" in v.upper():
        return "NIR"
    if "偏振" in v:
        return "Polarized"
    return None


def build_field_map(list_show: list[dict]) -> dict[str, str]:
    """id -> Chinese name"""
    return {str(x["id"]): x["name"] for x in (list_show or []) if x.get("id")}


def pick_item(item: dict[str, Any], fmap: dict[str, str], *names: str) -> str | None:
    name_to_id = {v: k for k, v in fmap.items()}
    for n in names:
        if n in name_to_id and name_to_id[n] in item:
            return item.get(name_to_id[n])
    # fuzzy: any key whose mapped name contains keyword
    for kid, val in item.items():
        label = fmap.get(str(kid), "")
        for n in names:
            if n in label and val:
                return val
    return None


def map_product(
    prod: dict[str, Any],
    fmap: dict[str, str],
    series_hint: str | None,
    scraped_at: str,
) -> dict[str, Any]:
    model = (prod.get("model") or "").strip()
    item = prod.get("item") or {}
    sensor = pick_item(item, fmap, "传感器", "传感器型号")
    res_raw = pick_item(item, fmap, "分辨率")
    fps_raw = pick_item(item, fmap, "帧率", "最大帧率")
    iface = pick_item(item, fmap, "接口", "数据接口")
    pixel = pick_item(item, fmap, "像元", "像元尺寸")
    color_cn = pick_item(item, fmap, "黑白/彩色", "颜色")

    res_w, res_h, res_text = parse_resolution_hv(
        str(res_raw).replace("×", "x") if res_raw else None
    )
    color = color_from_cn(color_cn) or color_from_model(model)
    series = series_from_model(model) or series_hint

    # interface: take first
    iface_norm = None
    if iface:
        first = str(iface).split(",")[0].strip()
        iface_norm = normalize_interface(first) or first

    pid = prod.get("id")
    return {
        "model": model,
        "brand": "大华/华睿",
        "series": series,
        "product_id": pid,
        "sensor": (sensor or "").strip() or None,
        "chip_vendor_guess": guess_sensor_vendor(sensor),
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": parse_pixel_um(pixel) if pixel else None,
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": (
            "黑白"
            if color == "Mono"
            else (
                "彩色"
                if color == "Color"
                else (color_cn if color_cn else None)
            )
        ),
        "mp": round(res_w * res_h / 1e6, 2) if res_w and res_h else None,
        "fps": parse_fps(fps_raw),
        "interface": iface_norm,
        "lens_mount": "C-mount",  # 面阵机壳默认；板级 AB 可能不同
        "listing": prod.get("listing"),
        "url": f"{BASE}/cn/product/vision/detail?id={pid}" if pid else None,
        "source": "irayple.com/productListNew?id=106",
        "status": "list_only",
        "scraped_at": scraped_at,
        "remark": None,
    }


def fetch_page(nav_id: str, page: int) -> dict[str, Any]:
    url = f"{LIST_URL}?id={nav_id}&attr=&page={page}&type="
    r = SESSION.get(url, timeout=60)
    r.raise_for_status()
    data = r.json()
    if data.get("status") not in ("00", "0", 0, "success"):
        # still try data
        pass
    return data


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
    print(f"[list] nav={nav_id} count={count} pages={total_page} fields={fmap}")

    rows: list[dict[str, Any]] = []
    series_map: dict[str, str] = {}
    try:
        children = SESSION.get(f"{CHILD_URL}?id={nav_id}", timeout=60).json().get("data") or []
        for c in children:
            series_map[str(c.get("nav_id"))] = c.get("nav_name") or ""
        print("[series]", [(c.get("nav_id"), c.get("nav_name")) for c in children])
    except Exception as e:
        print("[series] skip", e)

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
            rows.append(map_product(prod, fmap, "面阵", scraped_at))
        print(f"[list] page {page}/{total_page} +{len(lst)} cum={len(rows)}")
        if page < total_page:
            time.sleep(sleep_s)

    # AB 板级：镜头口改 No-mount / S-mount 启发式
    for r in rows:
        if r.get("series") == "AB":
            r["lens_mount"] = "Board"
            r["remark"] = "单板相机，镜头口视板卡版本"
        m = (r.get("model") or "").upper()
        if "BOARD" in m or re.search(r"AB\d", m):
            r["lens_mount"] = r.get("lens_mount") or "Board"

    # fill shutter from sensor_library if available
    sensor_lib = CLEAN_DIR / "sensor_library.json"
    if sensor_lib.exists():
        lib = {
            (x.get("sensor") or "").upper().replace(" ", ""): x
            for x in json.loads(sensor_lib.read_text(encoding="utf-8"))
        }
        n = 0
        for r in rows:
            sk = (r.get("sensor") or "").upper().replace(" ", "")
            s = lib.get(sk)
            if s and s.get("shutter") and not r.get("shutter"):
                r["shutter"] = s["shutter"]
                n += 1
            if s and s.get("optical_format") and not r.get("optical_format"):
                of = s["optical_format"]
                if not str(of).startswith("DATE"):
                    r["optical_format"] = of
        print(f"[enrich] shutter from sensor_library: {n}")

    return rows


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    # dedupe
    seen = set()
    deduped = []
    for r in rows:
        m = r.get("model")
        if not m or m in seen:
            continue
        seen.add(m)
        deduped.append(r)
    rows = deduped

    jpath = CLEAN_DIR / "dahua_cameras.json"
    cpath = CLEAN_DIR / "dahua_cameras.csv"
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
    print(f"[out] {jpath} ({len(rows)})")
    print(f"[out] {cpath}")

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        chips = build_index(rows)
        write_chips(chips, prefix="dahua_sensors")
    except Exception as e:
        print("[chip]", e)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("sensor", "传感器"),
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
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "大华华睿面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="E36C09")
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
    ws.column_dimensions["A"].width = 18

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "大华/华睿(iRAYPLE) 面阵工业相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A5"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A8"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 9):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "dahua_cameras.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "大华_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}")
    except PermissionError:
        alt = Path(r"C:\Users\22082\Desktop") / "大华_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}")
    print(f"[out] {out1}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nav-id", default=AREA_NAV_ID)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--sleep", type=float, default=0.3)
    args = ap.parse_args()

    rows = fetch_all(args.nav_id, args.max_pages, args.sleep)
    write_outputs(rows)
    print("[summary] series", Counter(r.get("series") for r in rows).most_common())
    print("[summary] color", Counter(r.get("color") for r in rows))
    print(
        f"[summary] res={sum(1 for r in rows if r.get('res_w'))}/{len(rows)} "
        f"pixel={sum(1 for r in rows if r.get('pixel_um'))} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"shutter={sum(1 for r in rows if r.get('shutter'))}"
    )


if __name__ == "__main__":
    main()
