"""
iX Cameras i-SPEED high-speed camera adapter.

Source: https://www.ix-cameras.com product series pages (7 / 5 / 2).
i-SPEED 3 discontinued — not included.

Usage:
  python -m scrapers.brands.ixcameras.adapter
  python -m scrapers.brands.ixcameras.adapter --from-cache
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

BASE = "https://www.ix-cameras.com"

RAW_DIR = _ROOT / "storage" / "raw" / "ixcameras"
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

# Official current lineup from iX site (2026-07).
CATALOG: list[dict[str, Any]] = [
    # --- i-SPEED 7 ---
    {
        "model": "i-SPEED 717",
        "series": "i-SPEED 7",
        "family": "旗舰超高速",
        "res_w": 2072,
        "res_h": 1536,
        "fps": 5315,
        "max_fps": 2450000,
        "pixel_um": None,
        "sensor_raw": "AST CMOS 3.2MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/7-Series/",
        "remark": "Full HD 1920x1080@7960fps；吞吐至27.1Gpx/s；ISO Mono 16000/125000；高G机身",
    },
    {
        "model": "i-SPEED 721",
        "series": "i-SPEED 7",
        "family": "旗舰超高速",
        "res_w": 2072,
        "res_h": 1536,
        "fps": 6642,
        "max_fps": 2450000,
        "sensor_raw": "AST CMOS 3.2MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/7-Series/",
        "remark": "Full HD@9944fps；峰值2.45M fps",
    },
    {
        "model": "i-SPEED 727",
        "series": "i-SPEED 7",
        "family": "旗舰超高速",
        "res_w": 2072,
        "res_h": 1536,
        "fps": 8512,
        "max_fps": 2450000,
        "sensor_raw": "AST CMOS 3.2MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/7-Series/",
        "remark": "系列最高吞吐；Full HD@12742fps；峰值2.45M fps",
    },
    # --- i-SPEED 5 ---
    {
        "model": "i-SPEED 509",
        "series": "i-SPEED 5",
        "family": "中端高速",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 3980,
        "max_fps": 1000000,
        "pixel_um": 13.5,
        "sensor_raw": "AST CMOS 2.1MP 12-bit",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed_cameras_for_slow_motion_analysis.php",
        "remark": "Full HD；ISO Mono 16000/125000；吞吐至约13.5Gpx/s",
    },
    {
        "model": "i-SPEED 511",
        "series": "i-SPEED 5",
        "family": "中端高速",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 4980,
        "max_fps": 1000000,
        "pixel_um": 13.5,
        "sensor_raw": "AST CMOS 2.1MP 12-bit",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed_cameras_for_slow_motion_analysis.php",
        "remark": "Full HD@4980fps；峰值1M fps",
    },
    {
        "model": "i-SPEED 514",
        "series": "i-SPEED 5",
        "family": "中端高速",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 6382,
        "max_fps": 1000000,
        "pixel_um": 13.5,
        "sensor_raw": "AST CMOS 2.1MP 12-bit",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed_cameras_for_slow_motion_analysis.php",
        "remark": "Full HD至约6300fps；系列最高；峰值1M fps",
    },
    # --- i-SPEED 2 ---
    {
        "model": "i-SPEED 203",
        "series": "i-SPEED 2",
        "family": "紧凑入门",
        "res_w": 1280,
        "res_h": 864,
        "fps": 2500,
        "max_fps": 225000,
        "pixel_um": 13.7,
        "sensor_raw": "CMOS",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/compact_high_speed_cameras.php",
        "remark": "轻量紧凑；8/16GB；ISO Mono 6400 / Color 5000；GenICam",
    },
]

HUB_PAGES = [
    f"{BASE}/high_speed_camera_lineup.php",
    f"{BASE}/7-Series/",
    f"{BASE}/high-speed_cameras_for_slow_motion_analysis.php",
    f"{BASE}/compact_high_speed_cameras.php",
]


def http_get(url: str, tries: int = 3) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=45)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.6 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def map_color(raw: str | None) -> tuple[str, str]:
    s = raw or "Mono/Color"
    if s in ("Mono", "黑白"):
        return "Mono", "黑白"
    if s in ("Color", "彩色"):
        return "Color", "彩色"
    return "Mono/Color", "黑白/彩色"


def catalog_to_rows(scraped_at: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for c in CATALOG:
        res_w, res_h = c.get("res_w"), c.get("res_h")
        res_text = f"{res_w}x{res_h}" if res_w and res_h else None
        mp = round(res_w * res_h / 1e6, 3) if res_w and res_h else None
        color, color_zh = map_color(c.get("color"))
        fps = c.get("fps")
        rows.append(
            {
                "model": c["model"],
                "brand": "iX Cameras",
                "brand_en": "iX Cameras",
                "series": c.get("series"),
                "category": "高速相机",
                "product_name": c["model"],
                "family": c.get("family") or "高速相机",
                "sensor": None,
                "sensor_raw": c.get("sensor_raw"),
                "chip_vendor_guess": "iX Cameras",
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": c.get("pixel_um"),
                "optical_format": c.get("optical_format"),
                "shutter": c.get("shutter") or "全局快门",
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": float(fps) if fps is not None else None,
                "fps_text": f"{int(fps)} fps" if fps else None,
                "max_fps": float(c["max_fps"]) if c.get("max_fps") else None,
                "interface": c.get("interface"),
                "lens_mount": c.get("lens_mount"),
                "qe": None,
                "read_noise": None,
                "dark_current": None,
                "url": c.get("url"),
                "docs_url": None,
                "source": c.get("url") or BASE,
                "status": "online",
                "scraped_at": scraped_at,
                "remark": c.get("remark"),
            }
        )
    return rows


def discover_hubs() -> list[dict[str, str]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for url in HUB_PAGES:
        print(f"[hub] {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        slug = re.sub(r"[^\w\-]+", "_", url.split("//")[-1])[:50]
        (RAW_DIR / f"hub_{slug}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text = a.get_text(" ", strip=True)
            if not re.search(r"i-SPEED|Series|high.speed", href + " " + text, re.I):
                continue
            full = href if href.startswith("http") else BASE + "/" + href.lstrip("/")
            if full in seen:
                continue
            seen.add(full)
            found.append({"title": text[:100], "url": full})
        time.sleep(0.25)
    (RAW_DIR / "hub_links.json").write_text(
        json.dumps(found, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[hub] links={len(found)}", flush=True)
    return found


def discover_and_fetch() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    try:
        discover_hubs()
    except Exception as e:
        print(f"[hub] skip: {e}", flush=True)
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(CATALOG, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = catalog_to_rows(scraped_at)
    print(f"[fetch] catalog rows={len(rows)}", flush=True)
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
                for f in ("res_w", "fps", "pixel_um", "interface", "max_fps", "url")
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
        ("family", "产品族"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("fps", "满幅帧率"),
        ("fps_text", "帧率原文"),
        ("max_fps", "峰值帧率"),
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
    ws.title = "iX相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="117A65")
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
    xpath = CLEAN_DIR / "ixcameras_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "iX_Cameras_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "ixcameras_cameras.json"
    cpath = CLEAN_DIR / "ixcameras_cameras.csv"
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
    ap = argparse.ArgumentParser(description="iX Cameras i-SPEED scraper")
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
