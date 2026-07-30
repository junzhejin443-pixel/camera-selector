"""
IDT (Integrated Design Tools) high-speed camera adapter.

Sources: idtcameras.com product pages, DEL Imaging dealer specs (2026-07).
Official site often blocks scrapers — catalog curated from published specs.

Usage:
  python -m scrapers.brands.idt.adapter
  python -m scrapers.brands.idt.adapter --from-cache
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

BASE = "https://idtcameras.com"
DEL = "https://www.delimaging.com"

RAW_DIR = _ROOT / "storage" / "raw" / "idt"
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

CATALOG: list[dict[str, Any]] = [
    # --- XStream Mini (current streaming/mini heads) ---
    {
        "model": "XSM-1540",
        "series": "XStream Mini",
        "family": "流式紧凑",
        "res_w": 1440,
        "res_h": 1024,
        "fps": 4700,
        "max_fps": 90000,
        "interface": "RT/Thunderbolt/系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/xstream-high-speed-mini-remote-camera/",
        "remark": "XStream Mini；降分辨率峰值约90kfps；接XStream RT处理器",
    },
    {
        "model": "XSM-HD",
        "series": "XStream Mini",
        "family": "流式紧凑",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 5350,
        "max_fps": 90000,
        "interface": "RT/Thunderbolt/系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/xstream-high-speed-mini-remote-camera/",
        "remark": "Full HD@5350fps；系列高帧率满幅",
    },
    {
        "model": "XSM-3520",
        "series": "XStream Mini",
        "family": "流式紧凑",
        "res_w": 2560,
        "res_h": 1440,
        "fps": 2350,
        "max_fps": 90000,
        "interface": "RT/Thunderbolt/系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/xstream-high-speed-mini-remote-camera/",
        "remark": "QHD 1440p",
    },
    {
        "model": "XSM-4K Veloce",
        "series": "XStream Mini",
        "family": "流式紧凑",
        "res_w": 3840,
        "res_h": 2160,
        "fps": 1000,
        "max_fps": 90000,
        "interface": "RT/Thunderbolt/系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/xstream-high-speed-mini-remote-camera/",
        "remark": "4K@1000fps",
    },
    {
        "model": "XSM-5K",
        "series": "XStream Mini",
        "family": "流式紧凑",
        "res_w": 5120,
        "res_h": 2880,
        "fps": 400,
        "max_fps": 90000,
        "interface": "RT/Thunderbolt/系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/xstream-high-speed-mini-remote-camera/",
        "remark": "5K@400fps；4K档约500fps",
    },
    # --- CrashCam Mini (200G onboard) ---
    {
        "model": "CCM-1520",
        "series": "CrashCam Mini",
        "family": "碰撞车载",
        "res_w": 1440,
        "res_h": 1024,
        "fps": 2000,
        "max_fps": None,
        "interface": "内录/USB-C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/crash-cam-mini-high-speed-imaging-crash-camera/",
        "remark": "200G冲击/40G振动；紧凑车载",
    },
    {
        "model": "CCM-1550",
        "series": "CrashCam Mini",
        "family": "碰撞车载",
        "res_w": 1440,
        "res_h": 1024,
        "fps": 5000,
        "max_fps": None,
        "interface": "内录/USB-C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/crash-cam-mini-high-speed-imaging-crash-camera/",
        "remark": "200G；8GB DDR；MicroSD可选",
    },
    {
        "model": "CCM-1925",
        "series": "CrashCam Mini",
        "family": "碰撞车载",
        "res_w": 1600,
        "res_h": 1200,
        "fps": 2500,
        "max_fps": None,
        "interface": "内录/LEMO",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/crash-cam-mini-high-speed-imaging-crash-camera/",
        "remark": "LEMO接口变体；8GB DDR",
    },
    {
        "model": "CCM-3525",
        "series": "CrashCam Mini",
        "family": "碰撞车载",
        "res_w": 2560,
        "res_h": 1440,
        "fps": 2200,
        "max_fps": None,
        "interface": "内录/USB-C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/crash-cam-mini-high-speed-imaging-crash-camera/",
        "remark": "200G密封；8GB DDR；至128GB MicroSD",
    },
    {
        "model": "CCM-3530",
        "series": "CrashCam Mini",
        "family": "碰撞车载",
        "res_w": 2560,
        "res_h": 1440,
        "fps": 3000,
        "max_fps": None,
        "interface": "内录/USB-C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/crash-cam-mini-high-speed-imaging-crash-camera/",
        "remark": "QHD@3000fps；8GB DDR",
    },
    # --- Os sealed compact ---
    {
        "model": "Os4",
        "series": "Os",
        "family": "密封紧凑",
        "res_w": 1024,
        "res_h": 1024,
        "fps": None,
        "max_fps": None,
        "interface": "系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/high-speed-cameras/",
        "remark": "Os密封系列；200G级；帧率详询厂家",
    },
    {
        "model": "Os7",
        "series": "Os",
        "family": "密封紧凑",
        "res_w": 1920,
        "res_h": 1280,
        "fps": None,
        "max_fps": None,
        "interface": "系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/high-speed-cameras/",
        "remark": "Os密封；200G",
    },
    {
        "model": "Os8",
        "series": "Os",
        "family": "密封紧凑",
        "res_w": 1600,
        "res_h": 1200,
        "fps": 8000,
        "max_fps": 194000,
        "interface": "系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/high-speed-cameras/",
        "remark": "满幅8000fps；峰值194k；-40~+50°C",
    },
    {
        "model": "Os10 UHD",
        "series": "Os",
        "family": "密封紧凑",
        "res_w": 3840,
        "res_h": 2400,
        "fps": None,
        "max_fps": None,
        "interface": "系统",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/high-speed-cameras/",
        "remark": "UHD级Os；200G；帧率详询",
    },
    # --- MotionPro Y classic ---
    {
        "model": "Y3S",
        "series": "MotionPro Y",
        "family": "经典科研",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 6000,
        "max_fps": 160000,
        "interface": "系统/GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/camera/idt-motionpro-y-series-compact-digital-cameras/",
        "remark": "经典Y系列；降分辨率约100k–160kfps",
    },
    {
        "model": "Y4S",
        "series": "MotionPro Y",
        "family": "经典科研",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 5100,
        "max_fps": 350000,
        "interface": "系统/GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/camera/idt-motionpro-y-series-compact-digital-cameras/",
        "remark": "Plus模式约10000fps满幅；峰值约350k",
    },
    {
        "model": "Y5S",
        "series": "MotionPro Y",
        "family": "经典科研",
        "res_w": 2352,
        "res_h": 1728,
        "fps": 500,
        "max_fps": 68000,
        "interface": "系统/GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/camera/idt-motionpro-y-series-compact-digital-cameras/",
        "remark": "4MP；Plus模式约1000fps满幅",
    },
    {
        "model": "Y7S",
        "series": "MotionPro Y",
        "family": "经典科研",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 12300,
        "max_fps": 300000,
        "interface": "系统/GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{DEL}/camera/idt-motionpro-y-series-compact-digital-cameras/",
        "remark": "HD@最高约12300fps（S3档）；亦有S1/S2 5000/7500档",
    },
]

HUB_PAGES = [
    f"{BASE}/",
    f"{BASE}/products-high-speed-cameras-and-processors/",
    f"{DEL}/high-speed-cameras/",
]


def http_get(url: str, tries: int = 3) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=40)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.6 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def map_color(raw: str | None) -> tuple[str, str]:
    return "Mono/Color", "黑白/彩色"


def catalog_to_rows(scraped_at: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for c in CATALOG:
        res_w, res_h = c.get("res_w"), c.get("res_h")
        res_text = f"{res_w}x{res_h}" if res_w and res_h else None
        mp = round(res_w * res_h / 1e6, 3) if res_w and res_h else None
        fps = c.get("fps")
        color, color_zh = map_color(c.get("color"))
        rows.append(
            {
                "model": c["model"] if c["model"].startswith("XSM") or c["model"].startswith("CCM") or c["model"].startswith("Os") or c["model"].startswith("Y") else c["model"],
                "brand": "IDT",
                "brand_en": "Integrated Design Tools",
                "series": c.get("series"),
                "category": "高速相机",
                "product_name": c["model"],
                "family": c.get("family") or "高速相机",
                "sensor": None,
                "sensor_raw": c.get("sensor_raw"),
                "chip_vendor_guess": None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": c.get("pixel_um"),
                "optical_format": None,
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


def discover_and_fetch() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for url in HUB_PAGES:
        print(f"[hub] {url}", flush=True)
        try:
            r = http_get(url)
            slug = re.sub(r"[^\w\-]+", "_", url.split("//")[-1])[:50]
            (RAW_DIR / f"hub_{slug}.html").write_text(
                r.text[:500000], encoding="utf-8", errors="replace"
            )
            print(f"  ok len={len(r.text)}", flush=True)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
        time.sleep(0.3)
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
                for f in ("res_w", "fps", "max_fps", "interface", "url")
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
        ("fps", "满幅帧率"),
        ("fps_text", "帧率原文"),
        ("max_fps", "峰值帧率"),
        ("interface", "接口"),
        ("shutter", "快门"),
        ("color", "颜色"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "IDT相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")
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
    xpath = CLEAN_DIR / "idt_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "IDT_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "idt_cameras.json"
    cpath = CLEAN_DIR / "idt_cameras.csv"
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
    ap = argparse.ArgumentParser(description="IDT high-speed camera scraper")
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
