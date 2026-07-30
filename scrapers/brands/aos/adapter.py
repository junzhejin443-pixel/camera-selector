"""
AOS Technologies high-speed camera adapter.

Source: https://www.aostechnologies.com product listings + detail pages.
Catalog curated from official Non High-G / High-G / MIL / PROMON pages (2026-07).

Usage:
  python -m scrapers.brands.aos.adapter
  python -m scrapers.brands.aos.adapter --from-cache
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

BASE = "https://www.aostechnologies.com"

RAW_DIR = _ROOT / "storage" / "raw" / "aos"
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

# res/fps = primary full-frame from product cards; max_fps = reduced-res peak.
CATALOG: list[dict[str, Any]] = [
    # --- PRI Non High-G ---
    {
        "model": "J-PRI",
        "series": "PRI",
        "family": "Non High-G",
        "res_w": 2560,
        "res_h": 1920,
        "fps": 2060,
        "max_fps": 4920,
        "pixel_um": 7.8,
        "optical_format": "4/3\"",
        "interface": "GigE",
        "lens_mount": "C / EF / RF",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/j-pri/",
        "remark": "Full HD 1920x1080@3550fps; 5MP class; Pay as you Record 许可",
    },
    {
        "model": "L-PRI",
        "series": "PRI",
        "family": "Non High-G",
        "res_w": 1920,
        "res_h": 1088,
        "fps": 3530,
        "max_fps": 5250,
        "pixel_um": 10.0,
        "optical_format": "4/3\"",
        "interface": "GigE",
        "lens_mount": "C / EF / RF",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/l-pri/",
        "remark": "Full HD 1920x1080@3530fps; 内存 8–128GB",
    },
    {
        "model": "M-PRI",
        "series": "PRI",
        "family": "Non High-G",
        "res_w": 1280,
        "res_h": 864,
        "fps": 3844,
        "max_fps": 4588,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/m-pri/",
        "remark": "1280x720@4588fps",
    },
    # --- VIT High-G ---
    {
        "model": "L-VIT Platinum",
        "series": "VIT",
        "family": "High-G",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 2500,
        "max_fps": 3740,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/l-vit-platinum/",
        "remark": "耐冲击至150g；车载碰撞；Rescue Flash",
    },
    {
        "model": "L-VIT 2500",
        "series": "VIT",
        "family": "High-G",
        "res_w": 1920,
        "res_h": 1080,
        "fps": 2500,
        "max_fps": 3740,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/l-vit-2500/",
        "remark": "High-G 车载碰撞",
    },
    {
        "model": "L-VIT 1000",
        "series": "VIT",
        "family": "High-G",
        "res_w": 1952,
        "res_h": 1080,
        "fps": 1000,
        "max_fps": 1504,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/l-vit-1000/",
        "remark": "紧凑车载；1920x1080@1000fps",
    },
    {
        "model": "N-VIT",
        "series": "VIT",
        "family": "High-G",
        "res_w": 1920,
        "res_h": 1400,
        "fps": 846,
        "max_fps": 2287,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/n-vit/",
        "remark": "1920x1080@1096fps；1280x720@2287fps",
    },
    {
        "model": "M-VIT Platinum",
        "series": "VIT",
        "family": "High-G",
        "res_w": 1280,
        "res_h": 864,
        "fps": 3716,
        "max_fps": 4451,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/m-vit-platinum/",
        "remark": "高帧率 High-G；1280x720@4451fps",
    },
    {
        "model": "M-VIT 4000",
        "series": "VIT",
        "family": "High-G",
        "res_w": 1280,
        "res_h": 864,
        "fps": 3716,
        "max_fps": 4451,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/m-vit-4000/",
        "remark": "High-G 高速事件",
    },
    # --- EM MIL ---
    {
        "model": "N-EM",
        "series": "EM",
        "family": "MIL",
        "res_w": 1920,
        "res_h": 1400,
        "fps": 846,
        "max_fps": 1530,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/n-em/",
        "remark": "MIL-STD 810；机载/地面；1920x1080@1096fps",
    },
    {
        "model": "Q-EM",
        "series": "EM",
        "family": "MIL",
        "res_w": 1696,
        "res_h": 1710,
        "fps": 500,
        "max_fps": 1546,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/q-em/",
        "remark": "恶劣环境；1280x720@1546fps",
    },
    {
        "model": "S-EM",
        "series": "EM",
        "family": "MIL",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 500,
        "max_fps": 718,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-cameras/detail/s-em/",
        "remark": "MIL 级；1280x720@718fps",
    },
    # --- PROMON Streaming ---
    {
        "model": "PROMON SCOPE G4",
        "series": "PROMON",
        "family": "Streaming",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 210,
        "max_fps": 295,
        "interface": "USB/Streaming",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-streaming/detail/promon-scope-g4/",
        "remark": "机械工程师用示波式高速流",
    },
    {
        "model": "PROMON U750",
        "series": "PROMON",
        "family": "Streaming",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 203,
        "max_fps": 284,
        "interface": "USB/Streaming",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-streaming/detail/promon-u750/",
        "remark": "产线故障排查入门流式",
    },
    {
        "model": "PROMON U800",
        "series": "PROMON",
        "family": "Streaming",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 210,
        "max_fps": 295,
        "interface": "USB/Streaming",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-streaming/detail/promon-u800/",
        "remark": "工业监控流式",
    },
    {
        "model": "PROMON U1000",
        "series": "PROMON",
        "family": "Streaming",
        "res_w": 1984,
        "res_h": 1264,
        "fps": 138,
        "max_fps": 350,
        "interface": "USB/Streaming",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-streaming/detail/promon-u1000/",
        "remark": "Full HD 1920x1080@166fps",
    },
    {
        "model": "PROMON Streamer",
        "series": "PROMON",
        "family": "Streaming",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 210,
        "max_fps": 295,
        "interface": "USB/Streaming",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-streaming/detail/promon-streamer/",
        "remark": "连续流式记录",
    },
    {
        "model": "PROMON 2000 HSR",
        "series": "PROMON",
        "family": "Streaming",
        "res_w": 1952,
        "res_h": 1080,
        "fps": 1000,
        "max_fps": 1498,
        "interface": "Streaming",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/high-speed-streaming/detail/promon-2000-hsr/",
        "remark": "高速产线监控；Full HD@1000fps",
    },
]

HUB_PAGES = [
    f"{BASE}/high-speed-camera/",
    f"{BASE}/high-speed-cameras/non-high-g/",
    f"{BASE}/high-speed-cameras/high-g/",
    f"{BASE}/high-speed-cameras/mil-rated/",
    f"{BASE}/slow-motion-camera/",
]


def http_get(url: str, tries: int = 4) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.7 + i)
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
                "brand": "AOS",
                "brand_en": "AOS Technologies",
                "series": c.get("series"),
                "category": "高速相机",
                "product_name": c["model"],
                "family": c.get("family") or "高速相机",
                "sensor": None,
                "sensor_raw": None,
                "chip_vendor_guess": None,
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
    """Best-effort crawl of hub pages for product links."""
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
        slug = url.rstrip("/").split("/")[-1] or "home"
        (RAW_DIR / f"hub_{slug}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "/detail/" not in href:
                continue
            full = href if href.startswith("http") else BASE + href
            if full in seen:
                continue
            seen.add(full)
            title = a.get_text(" ", strip=True)[:100]
            found.append({"title": title, "url": full})
        time.sleep(0.3)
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
        ("optical_format", "光学尺寸"),
        ("fps", "满幅帧率"),
        ("fps_text", "帧率原文"),
        ("max_fps", "峰值帧率"),
        ("interface", "接口"),
        ("shutter", "快门"),
        ("color", "颜色"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "AOS相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1B4F72")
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
    xpath = CLEAN_DIR / "aos_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "AOS_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "aos_cameras.json"
    cpath = CLEAN_DIR / "aos_cameras.csv"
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
    ap = argparse.ArgumentParser(description="AOS Technologies high-speed camera scraper")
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
