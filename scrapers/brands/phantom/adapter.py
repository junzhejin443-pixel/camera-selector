"""
Phantom (Vision Research / AMETEK) high-speed camera adapter.

Primary catalog from Chinese product pages (约克科技 highspeedcameras.com.cn)
and Vision Research CN site (phantomcameras.cn). EN site often blocks scrapers.

Usage:
  python -m scrapers.brands.phantom.adapter
  python -m scrapers.brands.phantom.adapter --from-cache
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

BASE_CN = "https://www.phantomcameras.cn"
BASE_YORK = "https://www.highspeedcameras.com.cn"
BASE_EN = "https://www.phantomhighspeed.com"

RAW_DIR = _ROOT / "storage" / "raw" / "phantom"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

# Full-frame primary res/fps; max_fps = reduced-resolution peak (from CN/York specs).
CATALOG: list[dict[str, Any]] = [
    # --- C-Series crash/safety (new, 2026) ---
    {
        "model": "C540J",
        "series": "C",
        "family": "碰撞安全",
        "res_w": 2560,
        "res_h": 1680,
        "fps": 1140,
        "max_fps": 50820,
        "pixel_um": 5.0,
        "optical_format": '1"',
        "sensor_raw": "BSI CMOS ForzaFAST581 4.3MP",
        "interface": "10GigE(JB3)",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/c-series/phantom-c540j",
        "remark": "170G抗冲击；1英寸；QE~60.7%；最小曝光3µs；RAM 14GB；JB3最多8路；兼容JB2；车载/地面碰撞",
    },
    {
        "model": "C980J",
        "series": "C",
        "family": "碰撞安全",
        "res_w": 3840,
        "res_h": 2160,
        "fps": 1180,
        "max_fps": 50820,
        "sensor_raw": "BSI CMOS 8MP UHD/4K-class",
        "interface": "10GigE(JB3)",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/c-series/phantom-c980j",
        "remark": "170G抗冲击；UHD 4K级；RAM约28GB；JB3最多8路；像素级变形/乘员运动学分析",
    },
    # --- TMX ultra high-speed BSI ---
    {
        "model": "TMX 7510",
        "series": "TMX",
        "family": "超高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 76000,
        "max_fps": 744670,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tmx/7510",
        "remark": "1MP@76kfps；Binned 640x384@308820；CineMag V；UV可选",
    },
    {
        "model": "TMX 6410",
        "series": "TMX",
        "family": "超高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 65940,
        "max_fps": 736280,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tmx/6410",
        "remark": "1MP@66kfps；Binned 24万像素@267640；UV可选",
    },
    {
        "model": "TMX 5010",
        "series": "TMX",
        "family": "超高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 50725,
        "max_fps": 583330,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tmx/5010",
        "remark": "1MP@50.7kfps；可升级至6410/7510；UV可选",
    },
    # --- T-Series ---
    {
        "model": "T4040",
        "series": "T",
        "family": "超高速",
        "res_w": 2560,
        "res_h": 1664,
        "fps": 9350,
        "max_fps": 444440,
        "sensor_raw": "BSI CMOS 4.2MP",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tseries/t4040",
        "remark": "4.2MP BSI；~40 Gpx/s；Binned可达444kfps",
    },
    {
        "model": "T2540",
        "series": "T",
        "family": "超高速",
        "res_w": 2560,
        "res_h": 1664,
        "fps": 5840,
        "max_fps": 277770,
        "sensor_raw": "BSI CMOS 4.2MP",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tseries/t2540",
        "remark": "4.2MP BSI；~25 Gpx/s",
    },
    {
        "model": "T3610",
        "series": "T",
        "family": "超高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 38040,
        "max_fps": 875000,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tseries/t3610",
        "remark": "紧凑机身；FAST选项峰值875kfps；UV可选",
    },
    {
        "model": "T2410",
        "series": "T",
        "family": "超高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 24270,
        "max_fps": 525000,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tseries/t2410",
        "remark": "紧凑；UV可选",
    },
    {
        "model": "T2110",
        "series": "T",
        "family": "超高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 21000,
        "max_fps": 483000,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_CN}/products/cameras/tseries/t2110",
        "remark": "紧凑 BSI；UV可选",
    },
    # --- KT compact scientific ---
    {
        "model": "KT810",
        "series": "KT",
        "family": "科研紧凑",
        "res_w": 1280,
        "res_h": 832,
        "fps": 7700,
        "max_fps": 600000,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/579.html",
        "remark": "~1.06MP BSI",
    },
    {
        "model": "KT840",
        "series": "KT",
        "family": "科研紧凑",
        "res_w": 2560,
        "res_h": 1664,
        "fps": 1800,
        "max_fps": 220000,
        "sensor_raw": "BSI CMOS 4.2MP",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/591.html",
        "remark": "4.25MP BSI",
    },
    {
        "model": "KT1210",
        "series": "KT",
        "family": "科研紧凑",
        "res_w": 1280,
        "res_h": 832,
        "fps": 12000,
        "max_fps": 500000,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/576.html",
    },
    {
        "model": "KT1240",
        "series": "KT",
        "family": "科研紧凑",
        "res_w": 2560,
        "res_h": 1664,
        "fps": 2900,
        "max_fps": 320000,
        "sensor_raw": "BSI CMOS 4.2MP",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/574.html",
    },
    {
        "model": "KT1610",
        "series": "KT",
        "family": "科研紧凑",
        "res_w": 1280,
        "res_h": 832,
        "fps": 15000,
        "max_fps": 500000,
        "sensor_raw": "BSI CMOS",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/575.html",
    },
    {
        "model": "KT1640",
        "series": "KT",
        "family": "科研紧凑",
        "res_w": 2560,
        "res_h": 1664,
        "fps": 3700,
        "max_fps": 420000,
        "sensor_raw": "BSI CMOS 4.2MP",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/573.html",
        "remark": "KT 系列高端 4MP",
    },
    # --- VEO ---
    {
        "model": "VEO 1310",
        "series": "VEO",
        "family": "通用高速",
        "res_w": 1280,
        "res_h": 960,
        "fps": 10860,
        "max_fps": None,
        "sensor_raw": "CMOS 1.2MP",
        "interface": "10GigE/GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/538.html",
        "remark": "13 Gpx/s；L/S 机型；高灵敏度",
    },
    {
        "model": "VEO 1010",
        "series": "VEO",
        "family": "通用高速",
        "res_w": 1280,
        "res_h": 960,
        "fps": 8300,
        "max_fps": None,
        "sensor_raw": "CMOS 1.2MP",
        "interface": "10GigE/GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/542.html",
        "remark": "10 Gpx/s；满幅约值按吞吐推算；L/S",
    },
    {
        "model": "VEO 710",
        "series": "VEO",
        "family": "通用高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 7500,
        "max_fps": 600000,
        "sensor_raw": "CMOS 1MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/479.html",
        "remark": "7 Gpx/s；L/S",
    },
    {
        "model": "VEO 610",
        "series": "VEO",
        "family": "通用高速",
        "res_w": 1280,
        "res_h": 960,
        "fps": 5610,
        "max_fps": 218970,
        "sensor_raw": "CMOS 1.2MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/559.html",
        "remark": "6.75 Gpx/s；L/S",
    },
    {
        "model": "VEO 640",
        "series": "VEO",
        "family": "通用高速",
        "res_w": 2560,
        "res_h": 1600,
        "fps": 1400,
        "max_fps": None,
        "sensor_raw": "CMOS 4MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/481.html",
        "remark": "4MP；L/S",
    },
    {
        "model": "VEO 440",
        "series": "VEO",
        "family": "通用高速",
        "res_w": 2560,
        "res_h": 1600,
        "fps": 1100,
        "max_fps": None,
        "sensor_raw": "CMOS 4MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/482.html",
        "remark": "4MP；L/S",
    },
    {
        "model": "VEO-E 340L",
        "series": "VEO-E",
        "family": "通用高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 3400,
        "max_fps": None,
        "sensor_raw": "CMOS 1MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/483.html",
        "remark": "教学/科研入门；L 机型",
    },
    {
        "model": "VEO-E 310L",
        "series": "VEO-E",
        "family": "通用高速",
        "res_w": 1280,
        "res_h": 800,
        "fps": 3100,
        "max_fps": None,
        "sensor_raw": "CMOS 1MP",
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/484.html",
        "remark": "教学/科研入门；L 机型",
    },
    # --- Miro C/N compact ---
    {
        "model": "Miro C211",
        "series": "Miro C",
        "family": "小型加固",
        "res_w": 1280,
        "res_h": 800,
        "fps": 1800,
        "max_fps": None,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/493.html",
        "remark": "紧凑；汽车/显微；帧率以型号级参考，详询厂家",
    },
    {
        "model": "Miro C321",
        "series": "Miro C",
        "family": "小型加固",
        "res_w": 1280,
        "res_h": 800,
        "fps": 2800,
        "max_fps": None,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/530.html",
        "remark": "紧凑加固；详询厂家精确满幅",
    },
    {
        "model": "Miro N5",
        "series": "Miro N",
        "family": "小型加固",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 1000,
        "max_fps": None,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/491.html",
        "remark": "超小型头；狭小空间",
    },
    # --- S machine vision CXP ---
    {
        "model": "S641",
        "series": "S",
        "family": "机器视觉流式",
        "res_w": 2560,
        "res_h": 1600,
        "fps": 1400,
        "max_fps": None,
        "interface": "CXP",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/495.html",
        "remark": "CXP 实时流；存储取决于主机",
    },
    {
        "model": "S711",
        "series": "S",
        "family": "机器视觉流式",
        "res_w": 1280,
        "res_h": 800,
        "fps": 7500,
        "max_fps": None,
        "interface": "CXP",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/568.html",
        "remark": "CXP 实时流",
    },
    {
        "model": "S991",
        "series": "S",
        "family": "机器视觉流式",
        "res_w": 1280,
        "res_h": 800,
        "fps": 9000,
        "max_fps": None,
        "interface": "CXP",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/498.html",
        "remark": "CXP 高吞吐实时流",
    },
    # --- 4K ---
    {
        "model": "Flex4K",
        "series": "4K",
        "family": "4K高清高速",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 1000,
        "max_fps": None,
        "sensor_raw": "CMOS 9.4MP",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/472.html",
        "remark": "4K 电影/科研；SDI；详询峰值",
    },
    {
        "model": "Flex4K GS",
        "series": "4K",
        "family": "4K高清高速",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 1000,
        "max_fps": None,
        "sensor_raw": "CMOS 全局快门 4K",
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/473.html",
        "remark": "Flex4K 全局快门变体",
    },
    {
        "model": "VEO4K 590",
        "series": "VEO4K",
        "family": "4K高清高速",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 590,
        "max_fps": None,
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/506.html",
        "remark": "4K VEO 平台",
    },
    {
        "model": "VEO4K 990",
        "series": "VEO4K",
        "family": "4K高清高速",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 990,
        "max_fps": None,
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/507.html",
        "remark": "4K VEO 高帧率",
    },
    {
        "model": "VEO4K PL-RLS",
        "series": "VEO4K",
        "family": "4K高清高速",
        "res_w": 4096,
        "res_h": 2304,
        "fps": None,
        "max_fps": None,
        "interface": "10GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE_YORK}/Good/detail/id/508.html",
        "remark": "PL 镜头座/卷帘等配置变体；帧率详询",
    },
]

HUB_PAGES = [
    f"{BASE_CN}/products",
    f"{BASE_CN}/products/cameras/tmx",
    f"{BASE_CN}/products/cameras/tseries",
    f"{BASE_CN}/products/cameras/ktseries",
    f"{BASE_YORK}/goods",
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
                "model": f"Phantom {c['model']}",
                "brand": "Phantom",
                "brand_en": "Vision Research",
                "series": c.get("series"),
                "category": "高速相机",
                "product_name": f"Phantom {c['model']}",
                "family": c.get("family") or "高速相机",
                "sensor": None,
                "sensor_raw": c.get("sensor_raw"),
                "chip_vendor_guess": "Vision Research",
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
                "source": c.get("url") or BASE_CN,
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
        slug = re.sub(r"[^\w\-]+", "_", url.split("//")[-1])[:60]
        (RAW_DIR / f"hub_{slug}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text = a.get_text(" ", strip=True)
            if not re.search(
                r"TMX|T\d{3,4}|KT\d+|VEO|Miro|Flex4K|S\d{3}|detail/id",
                href + " " + text,
                re.I,
            ):
                continue
            full = href if href.startswith("http") else (
                BASE_YORK + href if href.startswith("/") and "highspeed" not in url
                else (BASE_CN + href if href.startswith("/") else href)
            )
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
        key=lambda x: (x.get("family") or "", x.get("series") or "", x.get("model") or ""),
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
    ws.title = "Phantom相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="7B241C")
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
    xpath = CLEAN_DIR / "phantom_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "Phantom_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "phantom_cameras.json"
    cpath = CLEAN_DIR / "phantom_cameras.csv"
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
    print("[family]", dict(Counter(r.get("family") for r in rows)), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Phantom high-speed camera scraper")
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
