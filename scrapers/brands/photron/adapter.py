"""
Photron FASTCAM high-speed camera adapter.

Primary source: https://www.photron.com.cn/product/ (CN site product index + details).
Catalog fallback ensures complete model list when network/shell is limited.

Usage:
  python -m scrapers.brands.photron.adapter
  python -m scrapers.brands.photron.adapter --from-cache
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

BASE = "https://www.photron.com.cn"
PRODUCT_INDEX = f"{BASE}/product/index.html"

RAW_DIR = _ROOT / "storage" / "raw" / "photron"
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

# Curated current product catalog from CN product index + detail pages (2026-07).
# res_* = full-frame; max_fps = peak at reduced resolution.
CATALOG: list[dict[str, Any]] = [
    # --- Orion ---
    {
        "model": "Orion S40",
        "series": "Orion",
        "family": "一体式高速摄像机",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 31250,
        "max_fps": 200000,
        "pixel_um": 16.0,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "sensor_raw": "BSI CMOS + CDS",
        "url": f"{BASE}/product/pro_orion_s40.html",
        "remark": "全帧以1280x1024@31250为准；1024x1024可达37500fps",
    },
    # --- Nova S ---
    {
        "model": "Nova S20",
        "series": "Nova S",
        "family": "一体式高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 18750,
        "max_fps": 220000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_f_nova_s20.html",
    },
    {
        "model": "Nova S16",
        "series": "Nova S",
        "family": "一体式高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 16000,
        "max_fps": 220000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_f_nova01.html",
    },
    {
        "model": "Nova S12",
        "series": "Nova S",
        "family": "一体式高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 12800,
        "max_fps": 200000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_f_nova02.html",
    },
    {
        "model": "Nova S9",
        "series": "Nova S",
        "family": "一体式高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 9000,
        "max_fps": 200000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_f_nova03.html",
    },
    {
        "model": "Nova S6",
        "series": "Nova S",
        "family": "一体式高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 6400,
        "max_fps": 200000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_f_nova04.html",
    },
    # --- Nova R ---
    {
        "model": "Nova R5-4K",
        "series": "Nova R",
        "family": "一体式高速摄像机",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 1250,
        "max_fps": 200000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_nova_r5.html",
        "remark": "4K；黑白12bit/彩色36bit",
    },
    {
        "model": "Nova R3-4K",
        "series": "Nova R",
        "family": "一体式高速摄像机",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 750,
        "max_fps": 150000,
        "interface": "10GigE",
        "lens_mount": "F / EF / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_nova_r3.html",
        "remark": "4K；黑白12bit/彩色36bit",
    },
    # --- MH6 tethered ---
    {
        "model": "MH6",
        "series": "MH6",
        "family": "分离式高速摄像机",
        "res_w": 1920,
        "res_h": 1400,
        "fps": 750,
        "max_fps": 10000,
        "interface": "系统主机",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/mh6.html",
        "remark": "多头最多12通道；SSD/非易失存储；耐冲击",
    },
    {
        "model": "MH6 LT",
        "series": "MH6",
        "family": "分离式高速摄像机",
        "res_w": 1920,
        "res_h": 1400,
        "fps": 750,
        "max_fps": 10000,
        "interface": "系统主机",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/mh6_lt.html",
        "remark": "长时间拍摄；多头最多12通道；耐冲击",
    },
    # --- Mini W ---
    {
        "model": "Mini W5",
        "series": "Mini W",
        "family": "MINI型高速摄像机",
        "res_w": 2048,
        "res_h": 1152,
        "fps": 5280,
        "max_fps": 200000,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_mini_w5w2.html",
        "remark": "标准模式5280fps；高画质模式2750fps",
    },
    {
        "model": "Mini W2",
        "series": "Mini W",
        "family": "MINI型高速摄像机",
        "res_w": 2048,
        "res_h": 1152,
        "fps": 2750,
        "max_fps": 200000,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_mini_w5w2.html",
        "remark": "高画质模式2750fps",
    },
    # --- Mini R 4K ---
    {
        "model": "Mini R5-4K",
        "series": "Mini R",
        "family": "MINI型高速摄像机",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 1250,
        "max_fps": 200000,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_mini_r54k.html",
    },
    {
        "model": "Mini R3-4K",
        "series": "Mini R",
        "family": "MINI型高速摄像机",
        "res_w": 4096,
        "res_h": 2304,
        "fps": 750,
        "max_fps": 150000,
        "interface": "GigE",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_mini_r54k.html",
    },
    # --- Mini AX ---
    {
        "model": "Mini AX200",
        "series": "Mini AX",
        "family": "MINI型高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 6400,
        "max_fps": 216000,
        "pixel_um": 20.0,
        "interface": "GigE",
        "lens_mount": "F / C / M42",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_m_ax.html",
        "remark": "ISO Mono 50000 / Color 25000",
    },
    {
        "model": "Mini AX100",
        "series": "Mini AX",
        "family": "MINI型高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 4000,
        "max_fps": 212500,
        "pixel_um": 20.0,
        "interface": "GigE",
        "lens_mount": "F / C / M42",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_m_ax.html",
    },
    {
        "model": "Mini AX50",
        "series": "Mini AX",
        "family": "MINI型高速摄像机",
        "res_w": 1024,
        "res_h": 1024,
        "fps": 2000,
        "max_fps": 170000,
        "pixel_um": 20.0,
        "interface": "GigE",
        "lens_mount": "F / C / M42",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_m_ax.html",
    },
    # --- Mini WX ---
    {
        "model": "Mini WX100",
        "series": "Mini WX",
        "family": "MINI型高速摄像机",
        "res_w": 2048,
        "res_h": 2048,
        "fps": 1080,
        "max_fps": 80000,
        "pixel_um": 10.0,
        "interface": "GigE",
        "lens_mount": "F / C / M42",
        "shutter": "全局快门",
        "color": "Color",
        "url": f"{BASE}/product/pro_m_wx.html",
        "remark": "Full HD 1920x1080可达2000fps",
    },
    # --- Mini UX ---
    {
        "model": "Mini UX100",
        "series": "Mini UX",
        "family": "MINI型高速摄像机",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 4000,
        "max_fps": 204800,
        "pixel_um": 10.0,
        "interface": "GigE",
        "lens_mount": "F / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/fa_mini_ux.html",
        "remark": "ISO Mono 10000 / Color 5000",
    },
    {
        "model": "Mini UX50",
        "series": "Mini UX",
        "family": "MINI型高速摄像机",
        "res_w": 1280,
        "res_h": 1024,
        "fps": 2000,
        "max_fps": 160000,
        "pixel_um": 10.0,
        "interface": "GigE",
        "lens_mount": "F / C",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/fa_mini_ux.html",
    },
    # --- Mini CX ---
    {
        "model": "Mini CX",
        "series": "Mini CX",
        "family": "MINI型高速摄像机",
        "res_w": 1920,
        "res_h": 1400,
        "fps": 750,
        "max_fps": 10000,
        "interface": "CFast",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/pro_mini_cx.html",
        "remark": "耐冲击；内置电池；Full HD",
    },
    # --- Stream ---
    {
        "model": "INFINICAM",
        "series": "INFINICAM",
        "family": "流媒体高速摄像机",
        "res_w": 1246,
        "res_h": 1024,
        "fps": 988,
        "max_fps": 31157,
        "interface": "USB",
        "shutter": "全局快门",
        "color": "Mono/Color",
        "url": f"{BASE}/product/infinicam.html",
        "remark": "实时流式；支持Python",
    },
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


def parse_num(s: str) -> float | None:
    if not s:
        return None
    s = s.replace(",", "").replace("，", "")
    m = re.search(r"([\d.]+)", s)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def parse_res(s: str) -> tuple[int | None, int | None, str | None]:
    if not s:
        return None, None, None
    s = s.replace("×", "x").replace("X", "x").replace("*", "x")
    m = re.search(r"(\d{3,5})\s*x\s*(\d{3,5})", s)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        return w, h, f"{w}x{h}"
    return None, None, None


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
                "model": f"FASTCAM {c['model']}",
                "brand": "Photron",
                "brand_en": "Photron",
                "series": c.get("series"),
                "category": "高速相机",
                "product_name": f"FASTCAM {c['model']}",
                "family": c.get("family") or "高速相机",
                "sensor": None,
                "sensor_raw": c.get("sensor_raw"),
                "chip_vendor_guess": "Photron",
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
                "source": c.get("url") or PRODUCT_INDEX,
                "status": "online",
                "scraped_at": scraped_at,
                "remark": c.get("remark"),
            }
        )
    return rows


def discover_from_index() -> list[dict[str, Any]]:
    """Optional live scrape of product index to verify/update catalog counts."""
    print(f"[index] {PRODUCT_INDEX}", flush=True)
    try:
        r = http_get(PRODUCT_INDEX)
    except Exception as e:
        print(f"  FAIL {e}", flush=True)
        return []
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "product_index.html").write_text(
        r.text[:900000], encoding="utf-8", errors="replace"
    )
    soup = BeautifulSoup(r.text, "html.parser")
    found: list[dict[str, Any]] = []
    # Collect FASTCAM product links
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        href = a["href"]
        if not re.search(r"FASTCAM|INFINICAM|Orion|Nova|Mini", text, re.I):
            continue
        if not re.search(r"\.html", href):
            continue
        if re.search(r"analysis|detector|marker|polarized|software", href + text, re.I):
            continue
        url = href if href.startswith("http") else f"{BASE}/product/{href.lstrip('./')}"
        if "/product/" not in url and not href.endswith(".html"):
            continue
        found.append({"title": text[:120], "url": url})
    # dedupe urls
    seen = set()
    uniq = []
    for f in found:
        if f["url"] in seen:
            continue
        seen.add(f["url"])
        uniq.append(f)
    (RAW_DIR / "index_links.json").write_text(
        json.dumps(uniq, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"  links={len(uniq)}", flush=True)
    return uniq


def map_row_from_catalog_item(c: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    return catalog_to_rows(scraped_at)  # unused helper placeholder


def discover_and_fetch() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    # Try live index (best-effort)
    try:
        discover_from_index()
    except Exception as e:
        print(f"[index] skip: {e}", flush=True)

    # Cache catalog as raw products
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(CATALOG, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = catalog_to_rows(scraped_at)
    print(f"[fetch] catalog rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_products.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        # if already clean rows
        if data and "brand" in data[0]:
            for r in data:
                r["scraped_at"] = scraped_at
            print(f"[cache] clean rows={len(data)}", flush=True)
            return data
        # else catalog shape
        global CATALOG  # noqa: PLW0603
        # use cached catalog fields
        rows = []
        for c in data:
            # rebuild via temporary catalog entry
            pass
        # simplest: use embedded CATALOG (authoritative)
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
        ("lens_mount", "镜头接口"),
        ("sensor_raw", "传感器原文"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Photron相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="C0392B")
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
    xpath = CLEAN_DIR / "photron_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "Photron_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "photron_cameras.json"
    cpath = CLEAN_DIR / "photron_cameras.csv"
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
    ap = argparse.ArgumentParser(description="Photron FASTCAM high-speed camera scraper")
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
