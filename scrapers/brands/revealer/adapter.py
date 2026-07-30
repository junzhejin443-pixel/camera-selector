"""
千眼狼 Revealer (中科君达) high-speed / sCMOS camera adapter.

Source: https://www.gaosuxiangji.com product detail pages (性能参数).

Usage:
  python -m scrapers.brands.revealer.adapter
  python -m scrapers.brands.revealer.adapter --from-cache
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
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_fps, parse_pixel_um, parse_resolution_hv  # noqa: E402

BASE = "https://www.gaosuxiangji.com"

# Camera-only product detail IDs from site nav (exclude DIC/PIV/measurement systems).
PRODUCTS: list[dict[str, Any]] = [
    # ACE ultra high-speed
    {"id": 757, "series": "ACE", "family": "高速相机", "hint": "ACE 65"},
    {"id": 756, "series": "ACE", "family": "高速相机", "hint": "ACE 50"},
    {"id": 755, "series": "ACE", "family": "高速相机", "hint": "ACE 40"},
    # NEO high sensitivity
    {"id": 425, "series": "NEO", "family": "高速相机", "hint": "NEO 25"},
    {"id": 524, "series": "NEO", "family": "高速相机", "hint": "NEO 20"},
    {"id": 819, "series": "NEO", "family": "高速相机", "hint": "NEO 16"},
    {"id": 665, "series": "NEO", "family": "高速相机", "hint": "NEO 12.5"},
    {"id": 705, "series": "NEO", "family": "高速相机", "hint": "NEO 9"},
    {"id": 706, "series": "NEO", "family": "高速相机", "hint": "NEO 6"},
    # S large memory
    {"id": 426, "series": "S", "family": "高速相机", "hint": "S15k"},
    {"id": 427, "series": "S", "family": "高速相机", "hint": "S10k"},
    {"id": 707, "series": "S", "family": "高速相机", "hint": "S7k"},
    {"id": 708, "series": "S", "family": "高速相机", "hint": "S5k"},
    # M Pro / GR compact / realtime
    {"id": 433, "series": "M Pro", "family": "高速相机", "hint": "M3200"},
    {"id": 434, "series": "GR", "family": "高速相机", "hint": "GR2200"},
    {"id": 435, "series": "M Pro", "family": "高速相机", "hint": "M2200"},
    {"id": 711, "series": "GR", "family": "高速相机", "hint": "GR1000"},
    # G_Pro high resolution
    {"id": 437, "series": "G_Pro", "family": "高速相机", "hint": "G2110"},
    {"id": 714, "series": "G_Pro", "family": "高速相机", "hint": "G8MP"},
    {"id": 715, "series": "G_Pro", "family": "高速相机", "hint": "G5MP"},
    # sCMOS scientific
    {"id": 816, "series": "Lux", "family": "sCMOS", "hint": "Lux 2725"},
    {"id": 760, "series": "Qbit", "family": "sCMOS", "hint": "Qbit 4610"},
    {"id": 702, "series": "Gloria", "family": "sCMOS", "hint": "Gloria 6504"},
    {"id": 478, "series": "Gloria", "family": "sCMOS", "hint": "Gloria 1605"},
    {"id": 479, "series": "Gloria", "family": "sCMOS", "hint": "Gloria 1104"},
]

RAW_DIR = _ROOT / "storage" / "raw" / "revealer"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)

# Known label keys for 性能参数 tables (order does not matter).
SPEC_LABELS = {
    "型号",
    "传感器",
    "传感器类型",
    "分辨率",
    "最大分辨率",
    "满幅帧率",
    "最大帧率",
    "帧率",
    "像元尺寸",
    "像素尺寸",
    "数据接口",
    "镜头接口",
    "电子快门",
    "快门类型",
    "色彩",
    "彩色/黑白",
    "最小曝光时间",
    "最小曝光",
    "峰值量子效率",
    "量子效率",
    "读出噪声（典型值）",
    "读出噪声",
    "暗电流（典型值）",
    "暗电流",
    "高速RAM存储",
    "位深",
    "A/D输出",
}


def detail_url(pid: int) -> str:
    return f"{BASE}/home/category/detail/id/{pid}.html?detailType=1"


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
            time.sleep(0.8 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def normalize_model(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    s = s.replace("×", "x")
    # drop trailing junk
    s = re.sub(r"\s*[（(].*$", "", s).strip()
    # Lux / Qbit / Gloria
    m = re.search(
        r"\b((?:Lux|Qbit|Gloria)\s*\d+[A-Z0-9]*)\b",
        s,
        re.I,
    )
    if m:
        base = m.group(1)
        base = re.sub(r"(?i)^lux\s*", "Lux ", base)
        base = re.sub(r"(?i)^qbit\s*", "Qbit ", base)
        base = re.sub(r"(?i)^gloria\s*", "Gloria ", base)
        return re.sub(r"\s+", " ", base).strip()
    # ACE / NEO / S / G / M / GR families
    m = re.search(
        r"\b("
        r"ACE\s*\d+[A-Z0-9/]*|"
        r"NEO\s*\d+[A-Z0-9/]*|"
        r"S\d+[A-Z0-9/]*|"
        r"G\d+[A-Z0-9_]*\s*_?Pro|"
        r"G\d+[A-Z0-9/]*_Pro|"
        r"M\s*\d+[A-Z0-9/]*\s*_?Pro|"
        r"GR\s*\d+[A-Z0-9/]*|"
        r"G\d+[A-Z0-9/]*"
        r")\b",
        s,
        re.I,
    )
    if m:
        model = re.sub(r"\s+", "", m.group(1))
        # normalize ACE65M/C -> ACE 65M/C style? keep compact
        model = re.sub(r"(?i)^ace", "ACE", model)
        model = re.sub(r"(?i)^neo", "NEO", model)
        model = re.sub(r"(?i)^gr", "GR", model)
        model = re.sub(r"(?i)_pro$", "_Pro", model)
        model = re.sub(r"(?i)pro$", "Pro", model)
        return model
    return s


def parse_res_text(s: str) -> tuple[int | None, int | None, str | None]:
    if not s:
        return None, None, None
    s = s.replace("×", "x").replace("X", "x").replace("*", "x")
    # 5328 (H) x 4608 (V)
    m = re.search(r"(\d{3,5})\s*(?:\(H\))?\s*x\s*(\d{3,5})", s, re.I)
    if m:
        return int(m.group(1)), int(m.group(2)), f"{m.group(1)}x{m.group(2)}"
    return parse_resolution_hv(s)


def parse_fps_value(s: str) -> tuple[float | None, str | None]:
    if not s:
        return None, None
    # CXP 96 fps @8 bit, ...  — take first numeric fps
    m = re.search(r"([\d.,]+)\s*fps", s, re.I)
    if m:
        try:
            return float(m.group(1).replace(",", "")), s[:160]
        except ValueError:
            pass
    nums = re.findall(r"([\d.]+)", s.replace(",", ""))
    if nums:
        try:
            return float(nums[0]), s[:160]
        except ValueError:
            pass
    return parse_fps(s), s[:160]


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    parts: list[str] = []
    if "cxp" in low or "coax" in low:
        parts.append("CXP")
    if "10g" in low or "万兆" in s or "10gig" in low:
        parts.append("10GigE")
    elif "千兆" in s or "gige" in low:
        parts.append("GigE")
    if "usb3" in low or "usb 3" in s.lower() or "usb3.2" in low or "usb3.1" in low:
        parts.append("USB3")
    elif re.search(r"\busb\b", s, re.I) or "USB" in s:
        parts.append("USB")
    if parts:
        return "/".join(dict.fromkeys(parts))
    if re.search(r"fps|分辨率|像元|相机|mm|GB", s, re.I) or len(s) > 40:
        return None
    return s[:40]


def extract_kv_from_soup(soup: BeautifulSoup) -> dict[str, str]:
    """Parse 性能参数 as label/value pairs from tables or sequential text."""
    kv: dict[str, str] = {}

    # Prefer tables
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2:
                k, v = cells[0].strip(), cells[1].strip()
                if k and v and k != v:
                    kv[k] = v
            elif len(cells) == 1:
                # sometimes single cell "key: value"
                m = re.match(r"^([^:：]{1,20})[:：]\s*(.+)$", cells[0])
                if m:
                    kv[m.group(1).strip()] = m.group(2).strip()

    if any(k in kv for k in ("型号", "分辨率", "最大分辨率", "满幅帧率")):
        return kv

    # Fallback: walk text after 性能参数
    text = soup.get_text("\n", strip=True)
    idx = text.find("性能参数")
    if idx < 0:
        return kv
    chunk = text[idx : idx + 2500]
    # stop at 客户案例 / 资源中心
    for stop in ("客户案例", "资源中心", "我要下载", "了解更多"):
        j = chunk.find(stop, 4)
        if j > 0:
            chunk = chunk[:j]
            break

    lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
    # skip header
    if lines and lines[0] == "性能参数":
        lines = lines[1:]

    labels_re = re.compile(
        r"^(型号|传感器类型|传感器|分辨率|最大分辨率|典型分辨率\s*@?帧率|"
        r"满幅帧率|最大帧率|帧率|"
        r"像元尺寸|像素尺寸|数据接口|镜头接口|电子快门|快门类型|色彩|彩色/黑白|"
        r"最小曝光时间|最小曝光|峰值量子效率|量子效率|读出噪声（典型值）|读出噪声|"
        r"暗电流（典型值）|暗电流|高速RAM存储|位深|A/D输出|感光面积|"
        r"彩色/黑白|PIV跨帧时间|PIV跨帧)$"
    )
    i = 0
    while i < len(lines):
        line = lines[i]
        if labels_re.match(line) and i + 1 < len(lines):
            val = lines[i + 1]
            # skip if next is also a label
            if not labels_re.match(val):
                kv[line] = val
                i += 2
                continue
        i += 1
    return kv


def series_from_model(model: str, series_hint: str) -> str:
    m = (model or "").upper().replace(" ", "")
    if m.startswith("ACE"):
        return "ACE"
    if m.startswith("NEO"):
        return "NEO"
    if m.startswith("GR"):
        return "GR"
    if m.startswith("G") and "PRO" in m:
        return "G_Pro"
    if m.startswith("S") and re.match(r"S\d", m):
        return "S"
    if m.startswith("M") and "PRO" in m:
        return "M Pro"
    if m.startswith("LUX"):
        return "Lux"
    if m.startswith("QBIT"):
        return "Qbit"
    if m.startswith("GLORIA"):
        return "Gloria"
    return series_hint or "千眼狼"


def parse_product_html(
    html: str, meta: dict[str, Any], url: str
) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    kv = extract_kv_from_soup(soup)

    model_raw = kv.get("型号") or ""
    if not model_raw:
        # try title / breadcrumb
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        # NEO 25 M/C in title
        for cand in re.findall(
            r"(ACE\s*\d+\s*M/?C|NEO\s*\d+\s*M/?C|S\d+[A-Z0-9/]*|"
            r"G\d+[A-Z0-9_]*\s*_?Pro|Lux\s*\d+|Qbit\s*\d+|Gloria\s*\d+)",
            title,
            re.I,
        ):
            model_raw = cand
            break
        if not model_raw:
            h = soup.find(["h1", "h2"])
            if h:
                model_raw = h.get_text(" ", strip=True)

    model = normalize_model(model_raw)
    if not model or len(model) < 3:
        return None
    # reject non-camera pages
    if re.search(r"DIC|PIV|应变|粒子|测量系统|分析模块", model, re.I):
        return None

    res_src = kv.get("分辨率") or kv.get("最大分辨率") or ""
    # GR series uses "典型分辨率 @帧率" e.g. 1920x1088@2200 fps
    typ_res = (
        kv.get("典型分辨率 @帧率")
        or kv.get("典型分辨率@帧率")
        or kv.get("典型分辨率 帧率")
        or ""
    )
    if not res_src and typ_res:
        res_src = typ_res
    res_w, res_h, res_text = parse_res_text(res_src)

    fps_src = kv.get("满幅帧率") or kv.get("帧率") or ""
    if not fps_src and typ_res:
        fps_src = typ_res
    fps, fps_text = parse_fps_value(fps_src)
    max_fps, max_fps_text = parse_fps_value(kv.get("最大帧率") or "")

    pixel_src = kv.get("像元尺寸") or kv.get("像素尺寸") or ""
    pixel_um = parse_pixel_um(pixel_src)

    iface = map_interface(kv.get("数据接口"))
    sensor = kv.get("传感器") or kv.get("传感器类型")
    shutter = kv.get("电子快门") or kv.get("快门类型")
    qe = kv.get("峰值量子效率") or kv.get("量子效率")
    read_noise = kv.get("读出噪声（典型值）") or kv.get("读出噪声")
    dark = kv.get("暗电流（典型值）") or kv.get("暗电流")
    mount = kv.get("镜头接口")
    color_raw = kv.get("色彩") or kv.get("彩色/黑白") or ""
    memory = kv.get("高速RAM存储")

    # product name from page heading
    product_name = None
    for tag in soup.find_all(["h1", "h2", "h3"]):
        t = tag.get_text(" ", strip=True)
        if t and ("帧" in t or "相机" in t or "摄像机" in t or model[:3] in t):
            product_name = t[:120]
            break

    return {
        "model": model,
        "model_raw": model_raw,
        "_url": url,
        "_series_hint": meta.get("series") or "",
        "_family": meta.get("family") or "",
        "_product_id": meta.get("id"),
        "_kv": kv,
        "product_name": product_name,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "fps": fps,
        "fps_text": fps_text,
        "max_fps": max_fps,
        "max_fps_text": max_fps_text,
        "pixel_um": pixel_um,
        "interface": iface,
        "sensor_raw": sensor,
        "shutter": shutter,
        "qe": qe,
        "read_noise": read_noise,
        "dark_current": dark,
        "lens_mount": mount,
        "color_raw": color_raw,
        "memory": memory,
    }


def map_color(raw: str | None, model: str) -> tuple[str, str]:
    s = (raw or "") + " " + (model or "")
    if re.search(r"单色|黑白|Mono|M\b", s, re.I) and not re.search(
        r"彩色|Color|M/C|C\b", s, re.I
    ):
        return "Mono", "黑白"
    if re.search(r"M/C|彩色/黑白|黑白/彩色", s, re.I):
        return "Mono/Color", "黑白/彩色"
    if re.search(r"彩色|Color", s, re.I):
        return "Color", "彩色"
    if re.search(r"M/C", model, re.I):
        return "Mono/Color", "黑白/彩色"
    return "Mono/Color", "黑白/彩色"


def map_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    model = rec.get("model")
    if not model:
        return None
    family = rec.get("_family") or "高速相机"
    series = series_from_model(model, rec.get("_series_hint") or "")
    category = "sCMOS科学相机" if family == "sCMOS" else "高速相机"

    res_w, res_h = rec.get("res_w"), rec.get("res_h")
    mp = None
    if res_w and res_h:
        mp = round(int(res_w) * int(res_h) / 1e6, 3)

    color, color_zh = map_color(rec.get("color_raw"), model)
    iface = rec.get("interface")
    if not iface and family == "高速相机":
        iface = "10GigE/GigE"
    if not iface and family == "sCMOS":
        iface = map_interface(str(rec.get("_kv") or {}).get("数据接口") if isinstance(rec.get("_kv"), dict) else None)

    remark_parts = []
    if rec.get("max_fps"):
        remark_parts.append(f"峰值帧率={rec.get('max_fps_text') or rec.get('max_fps')}")
    if rec.get("memory"):
        remark_parts.append(f"存储={rec['memory']}")
    if rec.get("qe"):
        remark_parts.append(f"QE={rec['qe']}")

    mount = rec.get("lens_mount")
    if mount:
        mount = re.sub(r"\s+", " ", str(mount))[:60]

    return {
        "model": model,
        "brand": "千眼狼",
        "brand_en": "Revealer",
        "series": series,
        "category": category,
        "product_name": rec.get("product_name") or model,
        "family": family,
        "sensor": None,
        "sensor_raw": rec.get("sensor_raw"),
        "chip_vendor_guess": None,
        "res_w": int(res_w) if res_w else None,
        "res_h": int(res_h) if res_h else None,
        "res_text": rec.get("res_text"),
        "pixel_um": rec.get("pixel_um"),
        "optical_format": None,
        "shutter": rec.get("shutter"),
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": rec.get("fps"),
        "fps_text": rec.get("fps_text"),
        "max_fps": rec.get("max_fps"),
        "interface": iface,
        "lens_mount": mount,
        "qe": rec.get("qe"),
        "read_noise": rec.get("read_noise"),
        "dark_current": rec.get("dark_current"),
        "url": rec.get("_url"),
        "docs_url": None,
        "source": rec.get("_url") or "gaosuxiangji.com",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remark_parts) if remark_parts else None,
    }


def discover_and_fetch() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    products: list[dict[str, Any]] = []

    for p in PRODUCTS:
        url = detail_url(int(p["id"]))
        print(f"[detail] {p['series']} id={p['id']} {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        html_path = RAW_DIR / f"detail_{p['id']}.html"
        html_path.write_text(r.text[:900000], encoding="utf-8", errors="replace")
        rec = parse_product_html(r.text, p, url)
        if not rec:
            print("  parse empty", flush=True)
            continue
        print(
            f"  -> {rec.get('model')} {rec.get('res_text')} @{rec.get('fps')}",
            flush=True,
        )
        products.append(rec)
        time.sleep(0.35)

    (RAW_DIR / "all_products.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    rows = []
    for rec in products:
        row = map_row(rec, scraped_at)
        if row:
            rows.append(row)
    print(f"[fetch] products={len(products)} rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_products.json"
    if not path.exists():
        raise FileNotFoundError("all_products.json missing — run without --from-cache")
    products = json.loads(path.read_text(encoding="utf-8"))
    # re-parse from html cache if present for fresher fields
    rows = []
    for rec in products:
        pid = rec.get("_product_id")
        html_path = RAW_DIR / f"detail_{pid}.html" if pid else None
        if html_path and html_path.exists():
            meta = {
                "id": pid,
                "series": rec.get("_series_hint"),
                "family": rec.get("_family"),
            }
            fresh = parse_product_html(
                html_path.read_text(encoding="utf-8", errors="replace"),
                meta,
                rec.get("_url") or detail_url(int(pid)),
            )
            if fresh:
                rec = fresh
        row = map_row(rec, scraped_at)
        if row:
            rows.append(row)
    print(f"[cache] {len(products)} → {len(rows)}", flush=True)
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
                for f in ("res_w", "fps", "pixel_um", "interface", "max_fps", "url", "qe")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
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
        ("lens_mount", "镜头接口"),
        ("qe", "量子效率"),
        ("read_noise", "读出噪声"),
        ("dark_current", "暗电流"),
        ("sensor_raw", "传感器原文"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "千眼狼相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    for col, (key, title) in enumerate(cols, 1):
        cell = ws.cell(1, col, title)
        cell.font = hf
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
    for ri, row in enumerate(rows, 2):
        for ci, (key, _) in enumerate(cols, 1):
            val = row.get(key)
            cell = ws.cell(ri, ci, val)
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
    xpath = CLEAN_DIR / "revealer_cameras.xlsx"
    wb.save(xpath)
    print(f"[out] {xpath}", flush=True)
    try:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        desk = DESKTOP / "千眼狼_相机列表.xlsx"
        wb.save(desk)
        print(f"[out] {desk}", flush=True)
    except Exception as e:
        print(f"[warn] desktop xlsx: {e}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "revealer_cameras.json"
    cpath = CLEAN_DIR / "revealer_cameras.csv"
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

    # summary
    from collections import Counter

    ser = Counter(r.get("series") for r in rows)
    print("[series]", dict(ser), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="千眼狼 Revealer camera scraper")
    ap.add_argument("--from-cache", action="store_true", help="parse cached HTML/JSON only")
    args = ap.parse_args()
    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)
    print(f"[done] {len(rows)} cameras", flush=True)


if __name__ == "__main__":
    main()
