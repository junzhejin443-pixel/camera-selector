"""
锐芯微 Brigates line-scan adapter.

- Cameras: 高速TDI线阵相机 → brigates_linescan_cameras.*
- Sensors/modules: TDI/X-ray line chips & modules → brigates_linescan_sensors.*

Not Gpixel (长光辰芯).

Usage:
  python -m scrapers.brands.brigates.adapter_linescan
  python -m scrapers.brands.brigates.adapter_linescan --from-cache
  python -m scrapers.brands.brigates.adapter_linescan --cameras-only
  python -m scrapers.brands.brigates.adapter_linescan --sensors-only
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
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from playwright.sync_api import sync_playwright

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_pixel_um  # noqa: E402

BASE = "https://www.brigates.com"
CATS = [
    {
        "id": "tdi_camera",
        "url": f"{BASE}/products/gaosutdixianzhenxiangji/",
        "product_kind": "camera",
        "scan_type": "TDI",
        "family": "高速TDI线阵相机",
        "series_hint": "TDI-Cam",
    },
    {
        "id": "tdi_sensor",
        "url": f"{BASE}/products/chaogaozhenlutuxiangchuanganqi/",
        "product_kind": "sensor",
        "scan_type": "TDI",
        "family": "TDI线阵传感器芯片",
        "series_hint": "TDI-Sensor",
    },
    {
        "id": "xray_line_sensor",
        "url": f"{BASE}/products/xguangxianzhenchuanganqi/",
        "product_kind": "sensor",
        "scan_type": "X-ray-line",
        "family": "X光线阵传感器芯片",
        "series_hint": "X-ray-Sensor",
    },
    {
        "id": "xray_line_module",
        "url": f"{BASE}/products/xshexianxianzhentanceqi/",
        "product_kind": "module",
        "scan_type": "X-ray-line",
        "family": "X光线阵传感器模组",
        "series_hint": "X-ray-Module",
    },
]

# Extra camera detail pages sometimes not fully listed in first table page
EXTRA_CAMERA_URLS = [
    f"{BASE}/products/gaosutdixianzhenxiangji/93.html",
    f"{BASE}/products/gaosutdixianzhenxiangji/98.html",
    f"{BASE}/products/gaosutdixianzhenxiangji/105.html",
    f"{BASE}/products/gaosutdixianzhenxiangji/107.html",
    f"{BASE}/products/gaosutdixianzhenxiangji/108.html",
]

RAW_DIR = _ROOT / "storage" / "raw" / "brigates"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

MODEL_CAM_RE = re.compile(
    r"\b(LC[BGP]-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b",
    re.I,
)
MODEL_SENSOR_RE = re.compile(r"\b(BGXP\w+|MonetX\w+|i[A-Z]{2,4}(?:系列)?)\b", re.I)


def parse_res(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    s = (
        str(raw)
        .replace("×", "x")
        .replace("X", "x")
        .replace("（", "(")
        .replace("）", ")")
        .replace("\xa0", " ")
    )
    # 16384H×256V / 4096(H)×1024(V) / 2048H×(1024+256)V
    m = re.search(
        r"(\d+)\s*(?:\([Hh]\))?\s*[Hh]?\s*x\s*\(?\s*(\d+(?:\s*\+\s*\d+)?)\s*\)?\s*(?:\([Vv]\))?[Vv]?",
        s,
    )
    if m:
        w = int(m.group(1))
        h_part = m.group(2)
        if "+" in h_part:
            parts = [int(x) for x in re.findall(r"\d+", h_part)]
            h = sum(parts)
        else:
            h = int(h_part)
        return w, h, f"{w}x{h}"
    # P:12K B:3K
    m2 = re.search(r"P\s*:\s*([\d.]+)\s*K", s, re.I)
    if m2:
        k = float(m2.group(1))
        table = {2: 2048, 3: 3072, 4: 4096, 6: 6144, 8: 8192, 12: 12288, 16: 16384}
        w = table.get(int(k), int(round(k * 1024)))
        return w, None, s.strip()
    # 1536-10752 range → take max
    nums = [int(x) for x in re.findall(r"\d{3,5}", s)]
    if nums:
        return max(nums), None, s.strip()
    return None, None, s.strip() if s.strip() else None


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    vals: list[float] = []
    for n in re.findall(r"([\d.]+)\s*M\s*Hz", s, re.I):
        try:
            vals.append(float(n) * 1000.0)
        except ValueError:
            pass
    for n in re.findall(r"([\d.,]+)\s*k\s*Hz", s, re.I):
        try:
            vals.append(float(n.replace(",", "")))
        except ValueError:
            pass
    # 400kHz@1stage / 65kHz
    for n in re.findall(r"([\d.,]+)\s*kHz", s, re.I):
        try:
            vals.append(float(n.replace(",", "")))
        except ValueError:
            pass
    if vals:
        return max(vals), s
    return None, s


def parse_pixel(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("μ", "u").replace("µ", "u").replace("\xa0", " ")
    # 0.4mm → 400 um
    m_mm = re.search(r"([\d.]+)\s*mm", s, re.I)
    if m_mm and "um" not in s.lower():
        try:
            return float(m_mm.group(1)) * 1000.0
        except ValueError:
            pass
    m = re.search(r"([\d.]+)\s*um", s, re.I)
    if m:
        return float(m.group(1))
    # P:5~10μm → 5
    m2 = re.search(r"P\s*:\s*([\d.]+)", s, re.I)
    if m2:
        return float(m2.group(1))
    return parse_pixel_um(raw)


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    if "coax" in low or "cxp" in low:
        return "CXP"
    if "cof" in low or "100g" in low:
        return "CoF"
    if "10g" in low or "万兆" in s or "光纤" in s:
        return "10GigE"
    if "2.5g" in low:
        return "2.5GigE"
    if "千兆" in s or "gige" in low:
        return "GigE"
    if "lvds" in low or "serdes" in low:
        return "LVDS"
    return s[:40]


def series_from_model(model: str, family: str) -> str:
    m = (model or "").upper()
    if m.startswith("LCG"):
        return "LCG"
    if m.startswith("LCP"):
        return "LCP"
    if m.startswith("LCB"):
        return "LCB"
    if m.startswith("BGXP"):
        return "BGXP"
    if m.startswith("IDTX") or "IDTX" in m:
        return "iDTX"
    if m.startswith("ILX") or "ILX" in m:
        return "iLX"
    if m.startswith("INTX") or "INTX" in m:
        return "INTX"
    if m.startswith("IEX") or "IEX" in m:
        return "iEX"
    if m.startswith("MONET"):
        return "MonetX"
    if "定制" in (model or ""):
        return "定制TDI"
    return family or "锐芯微"


def map_color(model: str, scan_type: str) -> tuple[str, str]:
    m = (model or "").upper()
    if "X-ray" in scan_type or "X光" in scan_type:
        return "X-ray", "X射线"
    # LCP-C = color, LCP-M / LCG-M / LCB-M = mono
    if re.search(r"-C\d", m) or re.search(r"^LCP-C", m):
        return "Color", "彩色"
    if re.search(r"-M\d", m) or re.search(r"^LC[BGP]-M", m):
        return "Mono", "黑白"
    return "Mono", "黑白"


def clean_header(h: str) -> str:
    return re.sub(r"\s*筛选.*$", "", h or "").strip()


def parse_list_table(html: str, cat: dict[str, Any]) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    # map model -> detail url from links
    url_map: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not re.search(r"/\d+\.html", href):
            continue
        text = a.get_text(" ", strip=True)
        full = urljoin(BASE + "/", href)
        m = MODEL_CAM_RE.search(text) or MODEL_SENSOR_RE.search(text)
        if m:
            url_map[m.group(1)] = full
        elif text and "定制" in text:
            url_map[f"定制类#{href}"] = full
        elif text and len(text) < 40:
            url_map[text] = full

    rows_out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        raw_rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells) and not any("筛选" in (c or "") for c in cells):
                raw_rows.append(cells)
        if len(raw_rows) < 2:
            continue
        headers = [clean_header(h) for h in raw_rows[0]]
        # detect product table
        header_blob = " ".join(headers)
        if not re.search(r"产品名称|分辨率|有效像素|像素尺寸", header_blob):
            continue
        for cells in raw_rows[1:]:
            if not cells or not cells[0]:
                continue
            # pad
            while len(cells) < len(headers):
                cells.append("")
            rec = {headers[i]: cells[i] for i in range(len(headers)) if headers[i]}
            name = rec.get("产品名称") or cells[0]
            if not name or name in {"产品名称", "对比"}:
                continue
            # X-ray sensor table may shift columns (missing 曝光方式 values)
            if cat["id"] == "xray_line_sensor" and re.match(r"BGXP", name, re.I):
                # actual: name, optical, pixel, res, rate, iface
                if "μm" in (rec.get("曝光方式") or "") or "mm" in (rec.get("曝光方式") or ""):
                    rec = {
                        "产品名称": name,
                        "光学尺寸": cells[1] if len(cells) > 1 else "",
                        "像素尺寸": cells[2] if len(cells) > 2 else "",
                        "分辨率": cells[3] if len(cells) > 3 else "",
                        "最大帧率": cells[4] if len(cells) > 4 else "",
                        "数据接口": cells[5] if len(cells) > 5 else "",
                    }
            rec["_cat_id"] = cat["id"]
            rec["_product_kind"] = cat["product_kind"]
            rec["_scan_type"] = cat["scan_type"]
            rec["_family"] = cat["family"]
            # url
            url = url_map.get(name)
            if not url:
                for k, v in url_map.items():
                    if name in k or k in name:
                        url = v
                        break
            rec["_url"] = url or cat["url"]
            rec["_model"] = name.strip()
            rows_out.append(rec)
    return rows_out


def parse_detail_kv(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    kv: dict[str, str] = {}
    if soup.title:
        kv["_page_title"] = soup.title.get_text(strip=True)
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue
        # 2-col param tables
        for row in rows:
            if len(row) >= 2 and row[0] not in {"参数", "参数值"}:
                if re.search(r"型号|分辨率|行频|像元|接口|光学|TDI|传感器|像素", row[0]):
                    kv[row[0]] = " | ".join(row[1:])
        # multi-model header row like LCG-... | LCG-...
        if len(rows) >= 2 and all(MODEL_CAM_RE.search(c or "") for c in rows[0] if c):
            models = [c for c in rows[0] if c]
            for row in rows[1:]:
                key = row[0] if row else ""
                if not key or key in models:
                    continue
                for i, m in enumerate(models):
                    if i + 1 < len(row) and row[i + 1]:
                        kv[f"{key}@{m}"] = row[i + 1]
    return kv


def map_record(rec: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    model = (rec.get("_model") or rec.get("产品名称") or "").strip()
    if not model:
        return None
    # skip pure filter noise
    if model in {"筛选", "对比"}:
        return None

    kind = rec.get("_product_kind") or "camera"
    scan_type = rec.get("_scan_type") or "line-scan"
    family = rec.get("_family") or ""

    res_raw = (
        rec.get("分辨率")
        or rec.get("有效像素数")
        or rec.get("Nr of Active Pixels")
    )
    res_w, res_h, res_text = parse_res(res_raw)

    rate_raw = rec.get("最大帧率/行频") or rec.get("最大帧率") or rec.get("行频")
    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)

    pixel = parse_pixel(rec.get("像素尺寸") or rec.get("像元尺寸"))
    iface = map_interface(
        rec.get("数据接口") or rec.get("输出接口") or rec.get("接口")
    )
    optical = rec.get("光学尺寸") or rec.get("结构尺寸")
    color, color_zh = map_color(model, scan_type)

    tdi_stages = res_h if scan_type == "TDI" and res_h and res_h > 1 else None
    if tdi_stages is None and scan_type == "TDI":
        m = re.search(r"(\d+)\s*(?:级|stages?|V\b)", str(res_raw or ""), re.I)
        if m:
            tdi_stages = int(m.group(1))

    series = series_from_model(model, family)
    # custom sensor rows — uniquify model
    if "定制" in model:
        model = f"定制TDI-{res_text or optical or 'custom'}"
        series = "定制TDI"

    # iLX appears twice with different pixels — uniquify
    if model in {"iLX 系列", "iLX系列"} and pixel:
        model = f"iLX-{int(pixel)}um" if pixel >= 100 else f"iLX-{pixel}um"
    if model in {"iDTX 系列", "iDTX系列"}:
        model = "iDTX系列"
    if model in {"iEX系列", "iEX 系列"}:
        model = "iEX系列"
    if model in {"INTX 系列", "INTX系列"}:
        model = "INTX系列"

    category = {
        "camera": "TDI线阵相机",
        "sensor": "线阵传感器",
        "module": "线阵模组",
    }.get(kind, "线阵")
    if scan_type == "X-ray-line":
        category = f"X光{category}"
    elif scan_type == "TDI" and kind == "sensor":
        category = "TDI线阵传感器"

    if res_w:
        if res_w >= 12000:
            category = f"{category}-16K"
        elif res_w >= 7000:
            category = f"{category}-8K"
        elif res_w >= 3500:
            category = f"{category}-4K"
        elif res_w >= 1800:
            category = f"{category}-2K"

    return {
        "model": model,
        "brand": "锐芯微",
        "brand_en": "Brigates",
        "series": series,
        "category": category,
        "scan_type": scan_type,
        "product_kind": kind,
        "product_name": rec.get("_page_title") or f"{family} {model}",
        "family": family,
        "sensor": "ECCD/TDI" if "TDI" in scan_type and kind == "camera" else model,
        "sensor_raw": rec.get("传感器类型") or None,
        "chip_vendor_guess": "Brigates",
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": rec.get("曝光模式") or rec.get("曝光方式") or (
            "TDI" if scan_type == "TDI" else None
        ),
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface,
        "lens_mount": None,
        "tdi_stages": tdi_stages,
        "url": rec.get("_url"),
        "docs_url": None,
        "source": rec.get("_url") or family,
        "status": "online",
        "scraped_at": scraped_at,
        "remark": None,
    }


def fetch_with_playwright(
    *, cameras_only: bool = False, sensors_only: bool = False
) -> tuple[list[dict], list[dict]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    camera_recs: list[dict] = []
    sensor_recs: list[dict] = []
    all_raw: list[dict] = []

    cats = CATS
    if cameras_only:
        cats = [c for c in cats if c["product_kind"] == "camera"]
    if sensors_only:
        cats = [c for c in cats if c["product_kind"] in {"sensor", "module"}]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            locale="zh-CN",
        )
        page.set_default_timeout(90000)
        try:
            page.goto(BASE + "/", wait_until="commit", timeout=90000)
            page.wait_for_timeout(2000)
        except Exception as e:
            print(f"[warn] home: {e}", flush=True)

        for cat in cats:
            print(f"[cat] {cat['id']} {cat['url']}", flush=True)
            try:
                page.goto(cat["url"], wait_until="commit", timeout=90000)
                page.wait_for_timeout(3500)
                html = page.content()
            except Exception as e:
                print(f"  FAIL {e}", flush=True)
                # try cached
                cached = RAW_DIR / f"cat_{cat['id']}.html"
                if cached.exists():
                    html = cached.read_text(encoding="utf-8", errors="replace")
                    print("  using cache", flush=True)
                else:
                    continue
            (RAW_DIR / f"cat_{cat['id']}.html").write_text(
                html, encoding="utf-8", errors="replace"
            )
            recs = parse_list_table(html, cat)
            print(f"  rows {len(recs)}", flush=True)
            for r in recs:
                all_raw.append(r)
                if cat["product_kind"] == "camera":
                    camera_recs.append(r)
                else:
                    sensor_recs.append(r)

        # enrich camera details (optional extra URLs)
        if not sensors_only:
            detail_urls = []
            for r in camera_recs:
                u = r.get("_url")
                if u and re.search(r"\d+\.html", u):
                    detail_urls.append(u)
            for u in EXTRA_CAMERA_URLS:
                if u not in detail_urls:
                    detail_urls.append(u)
            for i, url in enumerate(detail_urls, 1):
                print(f"[detail] {i}/{len(detail_urls)} {url}", flush=True)
                try:
                    page.goto(url, wait_until="commit", timeout=90000)
                    page.wait_for_timeout(2500)
                    html = page.content()
                except Exception as e:
                    print(f"  FAIL {e}", flush=True)
                    continue
                safe = re.sub(r"[^\w\-]+", "_", url.split("/")[-1])
                (RAW_DIR / f"detail_{safe}").write_text(
                    html, encoding="utf-8", errors="replace"
                )
                kv = parse_detail_kv(html)
                # match existing by model in title
                title = kv.get("_page_title") or ""
                m = MODEL_CAM_RE.search(title)
                model_hint = m.group(1) if m else None
                matched = False
                for r in camera_recs:
                    rm = (r.get("_model") or "").upper()
                    # exact model match only (avoid LCG-M2K15CX1-H overwriting -S)
                    if model_hint and rm == model_hint.upper():
                        # only fill empty list fields; do not clobber list table
                        for k, v in kv.items():
                            if k.startswith("_") and k != "_page_title":
                                continue
                            list_key = {
                                "像元尺寸": "像素尺寸",
                                "最大帧率/行频": "最大帧率/行频",
                                "数据接口": "数据接口",
                                "光学尺寸": "光学尺寸",
                                "分辨率": "分辨率",
                                "传感器类型": "传感器类型",
                            }.get(k, k)
                            if v and not r.get(list_key):
                                r[list_key] = v
                        r["_url"] = url
                        if kv.get("_page_title"):
                            r["_page_title"] = kv["_page_title"]
                        matched = True
                        break
                if not matched:
                    # new model from extra URL
                    if model_hint:
                        rec = {
                            "_model": model_hint,
                            "产品名称": model_hint,
                            "_product_kind": "camera",
                            "_scan_type": "TDI",
                            "_family": "高速TDI线阵相机",
                            "_url": url,
                            "_page_title": title,
                            "分辨率": kv.get("分辨率"),
                            "像素尺寸": kv.get("像素尺寸") or kv.get("像元尺寸"),
                            "最大帧率/行频": kv.get("最大帧率/行频") or kv.get("行频"),
                            "数据接口": kv.get("数据接口") or kv.get("接口"),
                            "光学尺寸": kv.get("光学尺寸"),
                            "传感器类型": kv.get("传感器类型"),
                        }
                        # fill from kv keys
                        for k, v in kv.items():
                            if k in {"分辨率", "像素尺寸", "像元尺寸", "最大帧率/行频", "数据接口", "光学尺寸"}:
                                rec[k if k != "像元尺寸" else "像素尺寸"] = v
                        camera_recs.append(rec)
                        all_raw.append(rec)
                time.sleep(0.4)

        browser.close()

    (RAW_DIR / "all_spec_blocks.json").write_text(
        json.dumps(all_raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    cam_rows = [map_record(r, scraped_at) for r in camera_recs]
    sen_rows = [map_record(r, scraped_at) for r in sensor_recs]
    cam_rows = [r for r in cam_rows if r]
    sen_rows = [r for r in sen_rows if r]
    print(f"[fetch] cameras={len(cam_rows)} sensors/modules={len(sen_rows)}", flush=True)
    return cam_rows, sen_rows


def load_from_cache() -> tuple[list[dict], list[dict]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_spec_blocks.json"
    if not path.exists():
        raise FileNotFoundError("all_spec_blocks.json missing")
    blocks = json.loads(path.read_text(encoding="utf-8"))
    cams, sens = [], []
    for b in blocks:
        row = map_record(b, scraped_at)
        if not row:
            continue
        if row.get("product_kind") == "camera":
            cams.append(row)
        else:
            sens.append(row)
    print(f"[cache] cameras={len(cams)} sensors={len(sens)}", flush=True)
    return cams, sens


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "line_rate_khz", "interface", "pixel_um")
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

    # drop incomplete parent SKUs if a longer child exists
    # e.g. LCP-C04K05CX when LCP-C04K05CX-H100K is present
    keys = list(best.keys())
    drop: set[str] = set()
    for a in keys:
        for b in keys:
            if a != b and b.startswith(a + "-"):
                drop.add(a)
                break
    for k in drop:
        best.pop(k, None)

    return sorted(
        best.values(),
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


def write_json_csv(rows: list[dict[str, Any]], stem: str) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / f"{stem}.json"
    cpath = CLEAN_DIR / f"{stem}.csv"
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


def write_xlsx(
    rows: list[dict[str, Any]],
    *,
    stem: str,
    sheet_title: str,
    desktop_name: str,
    summary_title: str,
) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_kind", "产品类型"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线/TDI)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("tdi_stages", "TDI级数"),
        ("color", "颜色"),
        ("interface", "接口"),
        ("shutter", "快门/曝光"),
        ("optical_format", "光学/结构尺寸"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="C0392B")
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
    ws.column_dimensions["A"].width = 22

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = summary_title
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"型号数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: brigates.com（锐芯微，非长光辰芯Gpixel）"
    ws2["A10"] = "系列"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / f"{stem}.xlsx"
    out2 = DESKTOP / desktop_name
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / desktop_name.replace(".xlsx", "_新.xlsx")
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def summarize(label: str, rows: list[dict[str, Any]]) -> None:
    print(f"[summary {label}] n={len(rows)}", flush=True)
    print(f"  series {Counter(r.get('series') for r in rows).most_common()}", flush=True)
    print(f"  kind {Counter(r.get('product_kind') for r in rows).most_common()}", flush=True)
    print(
        f"  res={sum(1 for r in rows if r.get('res_w'))} "
        f"rate={sum(1 for r in rows if r.get('line_rate_khz') is not None)} "
        f"px={sum(1 for r in rows if r.get('pixel_um'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))}",
        flush=True,
    )
    if rows:
        s = rows[0]
        print(
            f"  sample {s.get('model')} res={s.get('res_text')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')}",
            flush=True,
        )


def main() -> None:
    ap = argparse.ArgumentParser(description="锐芯微 Brigates linescan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--cameras-only", action="store_true")
    ap.add_argument("--sensors-only", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        cams, sens = load_from_cache()
    else:
        cams, sens = fetch_with_playwright(
            cameras_only=args.cameras_only, sensors_only=args.sensors_only
        )

    if not args.sensors_only:
        cams = dedupe(cams)
        write_json_csv(cams, "brigates_linescan_cameras")
        write_xlsx(
            cams,
            stem="brigates_linescan_cameras",
            sheet_title="锐芯微线阵相机",
            desktop_name="锐芯微_线阵相机列表.xlsx",
            summary_title="锐芯微 Brigates — 高速TDI线阵相机",
        )
        summarize("cameras", cams)

    if not args.cameras_only:
        sens = dedupe(sens)
        write_json_csv(sens, "brigates_linescan_sensors")
        write_xlsx(
            sens,
            stem="brigates_linescan_sensors",
            sheet_title="锐芯微线阵传感器",
            desktop_name="锐芯微_线阵传感器列表.xlsx",
            summary_title="锐芯微 Brigates — 线阵传感器/模组（非整机）",
        )
        summarize("sensors", sens)

    (RAW_DIR / "linescan_import_meta.json").write_text(
        json.dumps(
            {
                "brand": "Brigates",
                "brand_zh": "锐芯微",
                "note": "Not Gpixel/长光辰芯",
                "cameras": len(cams) if not args.sensors_only else 0,
                "sensors_modules": len(sens) if not args.cameras_only else 0,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
