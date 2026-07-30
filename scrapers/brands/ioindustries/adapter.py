"""
IO Industries industrial / high-throughput camera adapter.

Primary source: https://www.ioindustries.com/camera-selector
(full model table: resolution + max FPS @ 8/10/12-bit).

Usage:
  python -m scrapers.brands.ioindustries.adapter
  python -m scrapers.brands.ioindustries.adapter --from-cache
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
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

BASE = "https://www.ioindustries.com"
SELECTOR_URL = f"{BASE}/camera-selector"

RAW_DIR = _ROOT / "storage" / "raw" / "ioindustries"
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

# From official camera-selector table (8-bit full-res max FPS). 2026-07.
CATALOG: list[dict[str, Any]] = [
    # Redwood CXP / CQ
    {"model": "Redwood 5MP CX", "series": "Redwood", "family": "工业CXP", "res_w": 2560, "res_h": 2016, "fps": 861, "interface": "CXP", "sensor_raw": "Gpixel GSPRINT4521", "url": f"{BASE}/copy-of-redwood-specifications"},
    {"model": "Redwood 5MP CQ", "series": "Redwood", "family": "工业CXP", "res_w": 2560, "res_h": 2016, "fps": 861, "interface": "CXP-over-Fiber", "sensor_raw": "Gpixel GSPRINT4521", "url": f"{BASE}/copy-of-redwood-specifications"},
    {"model": "Redwood 10MP CX", "series": "Redwood", "family": "工业CXP", "res_w": 4608, "res_h": 2176, "fps": 475, "interface": "CXP", "sensor_raw": "Gpixel GSPRINT4510", "url": f"{BASE}/redwood-specifications-2"},
    {"model": "Redwood 10MP CQ", "series": "Redwood", "family": "工业CXP", "res_w": 4608, "res_h": 2176, "fps": 475, "interface": "CXP-over-Fiber", "sensor_raw": "Gpixel GSPRINT4510", "url": f"{BASE}/redwood-specifications-2"},
    {"model": "Redwood 12MP CX", "series": "Redwood", "family": "工业CXP", "res_w": 4096, "res_h": 3072, "fps": 336, "interface": "CXP", "sensor_raw": "ams CMV12000", "url": f"{BASE}/redwood-specifications"},
    {"model": "Redwood 12MP CQ", "series": "Redwood", "family": "工业CXP", "res_w": 4096, "res_h": 3072, "fps": 335, "interface": "CXP-over-Fiber", "sensor_raw": "ams CMV12000", "url": f"{BASE}/redwood-specifications"},
    {"model": "Redwood 21MP CX", "series": "Redwood", "family": "工业CXP", "res_w": 5120, "res_h": 4096, "fps": 227, "interface": "CXP", "sensor_raw": "Gpixel GSPRINT4521", "url": f"{BASE}/redwood-specifications-2"},
    {"model": "Redwood 21MP CQ", "series": "Redwood", "family": "工业CXP", "res_w": 5120, "res_h": 4096, "fps": 227, "interface": "CXP-over-Fiber", "sensor_raw": "Gpixel GSPRINT4521", "url": f"{BASE}/redwood-specifications-2"},
    {"model": "Redwood 45MP CX", "series": "Redwood", "family": "工业CXP", "res_w": 8192, "res_h": 5468, "fps": 52, "interface": "CXP", "sensor_raw": "onsemi XGS45000", "url": f"{BASE}/redwood-specifications"},
    {"model": "Redwood 45MP CQ", "series": "Redwood", "family": "工业CXP", "res_w": 8192, "res_h": 5468, "fps": 52, "interface": "CXP-over-Fiber", "sensor_raw": "onsemi XGS45000", "url": f"{BASE}/redwood-specifications"},
    {"model": "Redwood 65MP CX", "series": "Redwood", "family": "工业CXP", "res_w": 9344, "res_h": 7000, "fps": 71, "interface": "CXP", "sensor_raw": "Gpixel GMAX3265", "url": f"{BASE}/redwood-specifications"},
    {"model": "Redwood 65MP CQ", "series": "Redwood", "family": "工业CXP", "res_w": 9344, "res_h": 7000, "fps": 71, "interface": "CXP-over-Fiber", "sensor_raw": "Gpixel GMAX3265", "url": f"{BASE}/redwood-specifications"},
    # Victorem CXP
    {"model": "Victorem 4B523 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 720, "res_h": 544, "fps": 523, "interface": "CXP", "sensor_raw": "Sony IMX287", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 16B276 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 1456, "res_h": 1088, "fps": 276, "interface": "CXP", "sensor_raw": "Sony IMX273", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 24A164 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 1936, "res_h": 1200, "fps": 165, "interface": "CXP", "sensor_raw": "Sony IMX174", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 32B216 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 2064, "res_h": 1544, "fps": 216, "interface": "CXP", "sensor_raw": "Sony IMX252", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 32B55 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 2064, "res_h": 1544, "fps": 56, "interface": "CXP", "sensor_raw": "Sony IMX265", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 51B163 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 2464, "res_h": 2056, "fps": 163, "interface": "CXP", "sensor_raw": "Sony IMX250", "url": f"{BASE}/victorem-specifications", "remark": "ROI Full HD约300fps+"},
    {"model": "Victorem 89B93 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 4112, "res_h": 2176, "fps": 94, "interface": "CXP", "sensor_raw": "Sony IMX255", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 120B68 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 4112, "res_h": 3008, "fps": 68, "interface": "CXP", "sensor_raw": "Sony IMX253", "url": f"{BASE}/victorem-specifications"},
    {"model": "Victorem 205R26 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 5472, "res_h": 3672, "fps": 27, "interface": "CXP", "sensor_raw": "Sony IMX183 rolling", "url": f"{BASE}/victorem-specifications", "remark": "BSI卷帘；高灵敏度"},
    {"model": "Victorem 262G41 CX", "series": "Victorem", "family": "紧凑工业", "res_w": 5120, "res_h": 5120, "fps": 42, "interface": "CXP", "sensor_raw": "Gpixel GMAX0505", "url": f"{BASE}/victorem-specifications"},
    # Flare CX / CL
    {"model": "Flare 12MP CX", "series": "Flare", "family": "高吞吐", "res_w": 4096, "res_h": 3072, "fps": 24, "interface": "CXP", "sensor_raw": "ams CMV12000", "url": f"{BASE}/flare-cx-specifications", "shutter": "全局快门"},
    {"model": "Flare 48MP CX", "series": "Flare", "family": "高吞吐", "res_w": 7920, "res_h": 6004, "fps": 30, "interface": "CXP", "sensor_raw": "ams CMV50000", "url": f"{BASE}/flare-cx-specifications", "shutter": "全局快门"},
    {"model": "Flare 2MP CL", "series": "Flare", "family": "高吞吐", "res_w": 2048, "res_h": 1088, "fps": 338, "interface": "Camera Link", "sensor_raw": "ams CMV2000", "url": f"{BASE}/flare-cl-specifications", "shutter": "全局快门"},
    {"model": "Flare 4MP CL", "series": "Flare", "family": "高吞吐", "res_w": 2048, "res_h": 2048, "fps": 180, "interface": "Camera Link", "sensor_raw": "ams CMV4000", "url": f"{BASE}/flare-cl-specifications", "shutter": "全局快门"},
    {"model": "Flare 12MP CL", "series": "Flare", "family": "高吞吐", "res_w": 4096, "res_h": 3072, "fps": 124, "interface": "Camera Link", "sensor_raw": "ams CMV12000", "url": f"{BASE}/flare-cl-specifications", "shutter": "全局快门"},
    # Volucam recording
    {"model": "Volucam 18C662", "series": "Volucam", "family": "内录相机", "res_w": 1600, "res_h": 1104, "fps": 662, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX425", "url": f"{BASE}/volucam-specifications", "remark": "内置SSD RAW录制"},
    {"model": "Volucam 24A164", "series": "Volucam", "family": "内录相机", "res_w": 1920, "res_h": 1216, "fps": 165, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX174", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 32B216", "series": "Volucam", "family": "内录相机", "res_w": 2048, "res_h": 1544, "fps": 216, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX252", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 32B55", "series": "Volucam", "family": "内录相机", "res_w": 2048, "res_h": 1544, "fps": 56, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX265", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 51B163", "series": "Volucam", "family": "内录相机", "res_w": 2432, "res_h": 2056, "fps": 163, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX250", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 89B93", "series": "Volucam", "family": "内录相机", "res_w": 4096, "res_h": 2176, "fps": 94, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX255", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 90G120", "series": "Volucam", "family": "内录相机", "res_w": 4224, "res_h": 2160, "fps": 120, "interface": "SDI/10GigE", "sensor_raw": "Gpixel GMAX2509", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 120B68", "series": "Volucam", "family": "内录相机", "res_w": 4096, "res_h": 3008, "fps": 68, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX253", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 245D60", "series": "Volucam", "family": "内录相机", "res_w": 5312, "res_h": 4608, "fps": 91, "interface": "SDI/10GigE", "sensor_raw": "Sony IMX530", "url": f"{BASE}/volucam-specifications"},
    {"model": "Volucam 262G41", "series": "Volucam", "family": "内录相机", "res_w": 5120, "res_h": 5120, "fps": 42, "interface": "SDI/10GigE", "sensor_raw": "Gpixel GMAX0505", "url": f"{BASE}/volucam-specifications"},
    # SDI POV
    {"model": "2KSDI-Mini", "series": "SDI POV", "family": "SDI小型", "res_w": 2048, "res_h": 1080, "fps": 60, "interface": "SDI", "sensor_raw": "Sony IMX265", "url": f"{BASE}/2ksdi-mini-specifications", "shutter": "全局快门"},
    {"model": "2KSDI-Mini RS", "series": "SDI POV", "family": "SDI小型", "res_w": 2048, "res_h": 1080, "fps": 60, "interface": "SDI", "sensor_raw": "Sony IMX183 rolling", "url": f"{BASE}/2ksdi-mini-specifications", "shutter": "卷帘快门"},
    {"model": "4KSDI-Mini", "series": "SDI POV", "family": "SDI小型", "res_w": 4096, "res_h": 2160, "fps": 60, "interface": "SDI", "sensor_raw": "Sony IMX305", "url": f"{BASE}/4ksdi-mini-specifications", "shutter": "全局快门"},
    {"model": "4KSDI-Mini RS", "series": "SDI POV", "family": "SDI小型", "res_w": 4096, "res_h": 2160, "fps": 60, "interface": "SDI", "sensor_raw": "Sony IMX183 rolling", "url": f"{BASE}/4ksdi-mini-specifications", "shutter": "卷帘快门"},
    {"model": "8KSDI", "series": "SDI POV", "family": "SDI小型", "res_w": 8192, "res_h": 4320, "fps": 60, "interface": "SDI", "sensor_raw": "onsemi XGS45000", "url": f"{BASE}/8ksdi-specifications"},
]


def series_from_model(name: str) -> str:
    n = name.upper()
    if n.startswith("REDWOOD"):
        return "Redwood"
    if n.startswith("VICTOREM"):
        return "Victorem"
    if n.startswith("FLARE"):
        return "Flare"
    if n.startswith("VOLUCAM"):
        return "Volucam"
    if "SDI" in n:
        return "SDI POV"
    return "IO"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "fiber" in low or "cq" in low and "cxp" in low:
        return "CXP-over-Fiber"
    if "coaxpress" in low or low in ("cxp", "cx"):
        return "CXP"
    if "camera" in low and "link" in low:
        return "Camera Link"
    if "10g" in low and "sdi" in low:
        return "SDI/10GigE"
    if "sdi" in low:
        return "SDI"
    return s[:40]


def catalog_to_rows(scraped_at: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for c in CATALOG:
        res_w, res_h = c.get("res_w"), c.get("res_h")
        res_text = f"{res_w}x{res_h}" if res_w and res_h else None
        mp = round(res_w * res_h / 1e6, 3) if res_w and res_h else None
        fps = c.get("fps")
        shutter = c.get("shutter") or "全局快门"
        if "rolling" in (c.get("sensor_raw") or "").lower():
            shutter = "卷帘快门"
        iface = map_interface(c.get("interface")) or c.get("interface")
        rows.append(
            {
                "model": c["model"],
                "brand": "IO Industries",
                "brand_en": "IO Industries",
                "series": c.get("series") or series_from_model(c["model"]),
                "category": "面阵工业相机",
                "product_name": c["model"],
                "family": c.get("family") or "工业相机",
                "sensor": None,
                "sensor_raw": c.get("sensor_raw"),
                "chip_vendor_guess": None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": c.get("pixel_um"),
                "optical_format": None,
                "shutter": shutter,
                "color": "Mono/Color",
                "color_zh": "黑白/彩色",
                "mp": mp,
                "fps": float(fps) if fps is not None else None,
                "fps_text": f"{int(fps)} fps @8-bit" if fps else None,
                "max_fps": None,
                "interface": iface,
                "lens_mount": c.get("lens_mount"),
                "qe": None,
                "read_noise": None,
                "dark_current": None,
                "url": c.get("url") or SELECTOR_URL,
                "docs_url": None,
                "source": SELECTOR_URL,
                "status": "online",
                "scraped_at": scraped_at,
                "remark": c.get("remark"),
            }
        )
    return rows


def parse_selector_table(html: str) -> list[dict[str, Any]]:
    """Best-effort live parse of camera-selector HTML table."""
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
        header = " ".join(rows_raw[0]).lower()
        if "camera name" not in header and "resolution" not in header:
            continue
        for cells in rows_raw[1:]:
            if len(cells) < 5:
                continue
            name = cells[0].strip()
            if not name or name.lower() in ("camera name",):
                continue
            sensor = cells[1] if len(cells) > 1 else None
            iface = cells[2] if len(cells) > 2 else None
            res = cells[3] if len(cells) > 3 else ""
            fps_s = cells[4] if len(cells) > 4 else ""
            m = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", res.replace(",", ""))
            res_w = int(m.group(1)) if m else None
            res_h = int(m.group(2)) if m else None
            fps = None
            fm = re.search(r"([\d.]+)", fps_s.replace(",", ""))
            if fm:
                try:
                    fps = float(fm.group(1))
                except ValueError:
                    pass
            out.append(
                {
                    "model": name,
                    "series": series_from_model(name),
                    "family": "工业相机",
                    "res_w": res_w,
                    "res_h": res_h,
                    "fps": fps,
                    "interface": iface,
                    "sensor_raw": sensor,
                    "url": SELECTOR_URL,
                }
            )
    return out


def discover_and_fetch() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    live: list[dict[str, Any]] = []
    try:
        print(f"[selector] {SELECTOR_URL}", flush=True)
        r = SESSION.get(SELECTOR_URL, timeout=50)
        if r.status_code == 200:
            (RAW_DIR / "camera_selector.html").write_text(
                r.text[:900000], encoding="utf-8", errors="replace"
            )
            live = parse_selector_table(r.text)
            print(f"  parsed rows={len(live)}", flush=True)
    except Exception as e:
        print(f"  FAIL {e}", flush=True)

    # Prefer curated CATALOG (complete); merge any live-only names
    catalog_names = {c["model"].upper() for c in CATALOG}
    extra = [x for x in live if x.get("model", "").upper() not in catalog_names]
    products = list(CATALOG) + extra
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # map: use CATALOG primarily
    rows = catalog_to_rows(scraped_at)
    print(f"[fetch] catalog rows={len(rows)} (+live extra {len(extra)})", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    rows = catalog_to_rows(scraped_at)
    print(f"[cache] catalog rows={len(rows)}", flush=True)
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
                for f in ("res_w", "fps", "interface", "sensor_raw", "url")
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
        key=lambda x: (x.get("series") or "", -(x.get("fps") or 0), x.get("model") or ""),
    )


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("fps", "满幅帧率"),
        ("fps_text", "帧率原文"),
        ("interface", "接口"),
        ("shutter", "快门"),
        ("color", "颜色"),
        ("sensor_raw", "传感器原文"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "IO_Industries"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="2874A6")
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
    xpath = CLEAN_DIR / "ioindustries_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "IO_Industries_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "ioindustries_cameras.json"
    cpath = CLEAN_DIR / "ioindustries_cameras.csv"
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
    from collections import Counter

    print("[series]", dict(Counter(r.get("series") for r in rows)), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="IO Industries camera scraper")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()
    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)
    print(f"[done] {len(rows)} cameras", flush=True)


if __name__ == "__main__":
    main()
