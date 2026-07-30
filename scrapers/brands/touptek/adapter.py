"""
杭州图谱光电 ToupTek 相机适配器。

Sources (series tables on CN site):
  - Microscopy / Low-Light / sCMOS / Industry / Multi-Iface / Autofocus / One / SWIR / sCCD / sNIRII

Usage:
  python -m scrapers.brands.touptek.adapter
  python -m scrapers.brands.touptek.adapter --from-cache
  python -m scrapers.brands.touptek.adapter --microscopy-only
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

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.touptekphotonics.com.cn"

# Category hubs → family label
CATEGORY_HUBS = [
    ("Microscopy", "显微成像", f"{BASE}/Microscopy/"),
    ("Low-Light", "微光制冷", f"{BASE}/Low-Light/"),
    ("sCMOS", "科学sCMOS", f"{BASE}/sCMOS/"),
    ("sCCD", "科学sCCD", f"{BASE}/sCCD/"),
    ("sNIRII", "NIR-II", f"{BASE}/sNIRII/"),
    ("SWIR", "短波红外", f"{BASE}/SWIR/"),
    ("Industry", "工业分析", f"{BASE}/Industry/"),
    ("Multi-Iface", "多接口HDMI", f"{BASE}/Multi-Iface/"),
    ("Autofocus", "自动对焦", f"{BASE}/Autofocus/"),
    ("One", "一体机", f"{BASE}/One/"),
    ("product", "产品中心", f"{BASE}/product/"),
]

# Fallback microscopy series if hub empty
MICROSCOPY_FALLBACK = [
    "E10ISPM",
    "E3ISPM-U3-CL",
    "E3ISPM",
    "E3CMOS",
    "U3ISPM",
    "U3CMOS",
    "ICMOS",
    "C3CMOS",
    "ECMOS",
    "UCMOS",
    "UA",
    "C2CMOS",
    "L3CMOS",
    "LCMOS",
    "SPCMOS",
    "S3CMOS",
    "SCMOS",
    "U3CCD",
    "EXCCD",
    "UHCCD",
    "LHCCD",
    "PUM",
    "ZOPE",
    "HCAM",
]

# Skip non-camera accessory series
SKIP_SERIES = re.compile(
    r"Adapter|Accessory|Lens|Lighting|LED|TPS|M-SD|ZoomObjective|MachineLens|"
    r"AdvancedLens|UniversalAdapter|BrandAdapter|TubeAdapter|SpecialMicroscope|"
    r"BSM|DIC100|BMM100|PLM100|FM100|Intell-Imaging|TPHD|VisionCore|DRL|AALRL|"
    r"manual|blog|contact|about",
    re.I,
)

RAW_DIR = _ROOT / "storage" / "raw" / "touptek"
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

SERIES_PATH_RE = re.compile(
    r"/(Microscopy|Low-Light|sCMOS|sCCD|sNIRII|SWIR|Industry|Multi-Iface|Autofocus|One)"
    r"/([A-Za-z0-9_\-]+)(?:/)?(?:$|\?)",
    re.I,
)


def http_get(url: str, tries: int = 4) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=60)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def family_from_url(url: str) -> str:
    u = url.lower()
    if "/microscopy/" in u:
        return "显微成像"
    if "/low-light/" in u:
        return "微光制冷"
    if "/scmos/" in u:
        return "科学sCMOS"
    if "/sccd/" in u:
        return "科学sCCD"
    if "/snirii/" in u:
        return "NIR-II"
    if "/swir/" in u:
        return "短波红外"
    if "/industry/" in u:
        return "工业分析"
    if "/multi-iface/" in u:
        return "多接口HDMI"
    if "/autofocus/" in u:
        return "自动对焦"
    if "/one/" in u:
        return "一体机"
    return "图谱光电"


def discover_series(*, microscopy_only: bool = False) -> list[tuple[str, str, str]]:
    """Return list of (series_slug, url, family)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    # key = url, value = (slug, family)
    found: dict[str, tuple[str, str]] = {}

    hubs = CATEGORY_HUBS
    if microscopy_only:
        hubs = [h for h in CATEGORY_HUBS if h[0] == "Microscopy"]

    for cat_id, family, hub_url in hubs:
        print(f"[hub] {cat_id} {hub_url}", flush=True)
        try:
            r = http_get(hub_url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        safe = re.sub(r"[^\w\-]+", "_", cat_id)
        (RAW_DIR / f"hub_{safe}.html").write_text(
            r.text[:900000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        n = 0
        for a in soup.find_all("a", href=True):
            href = a["href"]
            m = SERIES_PATH_RE.search(href)
            if not m:
                continue
            cat, slug = m.group(1), m.group(2)
            if SKIP_SERIES.search(slug) or SKIP_SERIES.search(href):
                continue
            # skip deep product pages with 3+ path segments after category
            # /Microscopy/E3ISPM/E3ISPM45000KPA
            path = href.split("?")[0].rstrip("/")
            parts = [p for p in path.split("/") if p]
            # expect .../Category/Series
            if len(parts) >= 2 and parts[-2].lower() == cat.lower():
                series_slug = parts[-1]
            else:
                continue
            if series_slug.lower() in {
                "microscopy",
                "low-light",
                "scmos",
                "industry",
                "multi-iface",
                "autofocus",
                "one",
                "swir",
                "sccd",
                "snirii",
            }:
                continue
            url = urljoin(BASE + "/", href.split("?")[0])
            # normalize to series root (drop product leaf)
            mm = SERIES_PATH_RE.search(url)
            if mm:
                url = f"{BASE}/{mm.group(1)}/{mm.group(2)}"
                series_slug = mm.group(2)
            fam = family_from_url(url) or family
            if microscopy_only and fam != "显微成像":
                continue
            if url not in found:
                found[url] = (series_slug, fam)
                n += 1
        print(f"  +{n} unique total={len(found)}", flush=True)
        time.sleep(0.25)

    # always ensure known microscopy series are present
    for slug in MICROSCOPY_FALLBACK:
        url = f"{BASE}/Microscopy/{slug}"
        found.setdefault(url, (slug, "显微成像"))

    items = sorted(
        [(slug, url, fam) for url, (slug, fam) in found.items()],
        key=lambda x: (x[2], x[0]),
    )
    print(f"[discover] series={len(items)}", flush=True)
    return items


def clean_header(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").strip())


def parse_series_table(
    html: str, series: str, page_url: str, family: str
) -> list[dict[str, Any]]:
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
        headers = [clean_header(h) for h in rows_raw[0]]
        blob = " ".join(headers)
        if not re.search(r"产品型号|型号", blob):
            continue
        if not re.search(r"分辨率|传感器|帧率|像素", blob):
            continue

        # detail links per row
        link_by_model: dict[str, str] = {}
        for tr in table.find_all("tr")[1:]:
            a = tr.find("a", href=True)
            if not a:
                continue
            tds = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            model = tds[0] if tds else a.get_text(" ", strip=True)
            if model:
                link_by_model[model] = urljoin(BASE + "/", a["href"])

        for cells in rows_raw[1:]:
            if not cells or not cells[0]:
                continue
            while len(cells) < len(headers):
                cells.append("")
            rec = {
                headers[i]: cells[i]
                for i in range(min(len(headers), len(cells)))
                if headers[i]
            }
            model = (rec.get("产品型号") or cells[0] or "").strip()
            if not model or model in {"产品型号", "型号"}:
                continue
            if re.search(r"^所有|^重置", model):
                continue
            rec["_model"] = model
            rec["_series"] = series
            rec["_family"] = family
            rec["_url"] = link_by_model.get(model) or page_url
            rec["_page_url"] = page_url
            out.append(rec)
    return out


def pick(rec: dict[str, Any], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in rec.items():
            if pk.startswith("_"):
                continue
            if k.lower() == pk.lower() or k in pk:
                if pv:
                    return str(pv).strip()
    return None


def parse_res_field(raw: str | None) -> tuple[int | None, int | None, str | None, float | None]:
    if not raw:
        return None, None, None, None
    s = str(raw).replace("×", "x").replace("X", "x")
    # 45M (8176×5616)
    m = re.search(r"(\d+(?:\.\d+)?)\s*M\s*\(?\s*(\d+)\s*x\s*(\d+)", s, re.I)
    if m:
        mp = float(m.group(1))
        w, h = int(m.group(2)), int(m.group(3))
        return w, h, f"{w}x{h}", mp
    m2 = re.search(r"(\d+)\s*x\s*(\d+)", s, re.I)
    if m2:
        w, h = int(m2.group(1)), int(m2.group(2))
        return w, h, f"{w}x{h}", round(w * h / 1e6, 2)
    return parse_resolution_hv(s) + (None,)  # type: ignore


def parse_sensor_field(raw: str | None) -> tuple[str | None, str | None, str | None]:
    """Return sensor_name, optical_format, sensor_raw."""
    if not raw:
        return None, None, None
    s = str(raw).replace("\xa0", " ").replace("|", " ")
    # IMX294 (C,RS) 1.4" (22.96mm) | 18.93mm × 13.00mm
    sensor = None
    m = re.search(r"\b(IMX\d+[A-Z0-9]*|GSENSE\w+|GMAX\w+|GSPRINT\w+|AR\d+\w*|MT\d+\w*)\b", s, re.I)
    if m:
        sensor = m.group(1)
    else:
        m2 = re.search(r"^(SONY\s+Special|[A-Za-z0-9\-]+)", s, re.I)
        if m2:
            sensor = m2.group(1).strip()
    ofmt = None
    m3 = re.search(r'(\d+(?:\.\d+)?\s*["″]|1/\d+(?:\.\d+)?["″]?|\d/\d+["″]?)', s)
    if m3:
        ofmt = m3.group(1).replace("″", '"')
    elif re.search(r"\d+(?:\.\d+)?\s*mm", s):
        ofmt = re.search(r"[\d.]+\s*mm(?:\s*[x×]\s*[\d.]+\s*mm)?", s)
        ofmt = ofmt.group(0) if ofmt else None
    return sensor, ofmt, s[:120]


def parse_fps_field(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    # take max full-res-ish first fps number, prefer first listed (usually full res)
    m = re.search(r"([\d.]+)\s*fps", s, re.I)
    if m:
        try:
            return float(m.group(1)), s[:200]
        except ValueError:
            pass
    return parse_fps(s), s[:200]


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    if "usb3.2" in low or "usb32" in low:
        return "USB3.2"
    if "usb3" in low:
        return "USB3"
    if "usb2" in low:
        return "USB2"
    if "cameralink" in low or "camera link" in s.lower():
        if "usb" in low:
            return "USB3+CL"
        return "CL"
    if "10g" in low:
        return "10GigE"
    if "gige" in low:
        return "GigE"
    if "cxp" in low or "coax" in low:
        return "CXP"
    if "hdmi" in low:
        return "HDMI"
    return s[:40]


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    blob = f"{raw or ''} {model}".lower()
    m = (model or "").upper()
    # ToupTek: KPA/KPB often color; MA mono
    if re.search(r"KMA|KM[A-Z]?$|_M\b|mono", m) or "黑白" in (raw or ""):
        return "Mono", "黑白"
    if "mono" in blob and "color" not in blob and "彩色" not in (raw or ""):
        return "Mono", "黑白"
    if "彩色" in (raw or "") or "color" in blob or re.search(r"KP[A-Z]?$", m):
        return "Color", "彩色"
    # icon alt text empty often — default color for microscopy consumer lines
    if re.search(r"KPA|KPB|KPC|KPD|KPE$", m):
        return "Color", "彩色"
    return "Color", "彩色"


# Spec-table field labels sometimes scraped as "model" on CN product pages
_JUNK_MODEL = re.compile(
    r"^(供电|像素尺寸|光学系统|分辨率|存储功能|尺寸|工作湿度|工作距离|快门类型|"
    r"接口类型|文件格式|物理参数|环境要求|视野范围|输出性能|重量)$"
)


def map_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    model = (rec.get("_model") or "").strip()
    # strip 停产 tag into status
    status = "online"
    if "停产" in model:
        status = "discontinued"
        model = re.sub(r"\s*[\(（]?停产[\)）]?", "", model).strip()
    if not model:
        return None
    if _JUNK_MODEL.match(model) or (
        re.fullmatch(r"[\u4e00-\u9fff\s/（）()\-·]+", model)
        and not re.search(r"[A-Za-z0-9]", model)
    ):
        return None

    series = rec.get("_series") or ""
    if not series:
        pref = re.match(r"^([A-Za-z]+\d*[A-Za-z]+)", model)
        series = pref.group(1) if pref else model
    family = rec.get("_family") or family_from_url(rec.get("_page_url") or "")

    sensor_raw = pick(rec, "传感器/尺寸", "传感器", "芯片")
    sensor, optical, sraw = parse_sensor_field(sensor_raw)
    vendor = guess_sensor_vendor(sensor or "") if sensor else None
    if not vendor and sensor_raw and re.search(r"sony|imx", sensor_raw, re.I):
        vendor = "Sony"
    if not vendor and sensor and sensor.upper().startswith("GSENSE"):
        vendor = "Gpixel"

    res_raw = pick(rec, "分辨率")
    res_w, res_h, res_text, mp = parse_res_field(res_raw)
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    pixel = parse_pixel_um(pick(rec, "像素尺寸", "像元尺寸"))
    shutter = normalize_shutter(pick(rec, "快门方式", "快门"))
    fps, fps_text = parse_fps_field(pick(rec, "帧率", "最大帧率"))
    iface = map_interface(pick(rec, "数据接口", "接口"))
    color, color_zh = map_color(pick(rec, "色彩", "颜色"), model)

    # mount guess
    mount = "C-mount"
    if re.search(r"S3CMOS|SCMOS|SPCMOS|LCMOS", series or model, re.I):
        mount = "23.2mm eyepiece"
    if re.search(r"LHCCD", model, re.I):
        mount = "M42"
    if re.search(r"EF|AFU", model, re.I):
        mount = "EF-mount"

    category = family or "相机"
    if family == "显微成像":
        category = "显微相机"
        if re.search(r"CCD", series or model, re.I):
            category = "显微CCD"
        if re.search(r"LHCCD", model, re.I):
            category = "显微线阵CCD"
        if re.search(r"PUM|ZOPE|HCAM", series or model, re.I):
            category = "便携数码显微镜"
    elif family == "微光制冷":
        category = "制冷显微/科研"
    elif family == "科学sCMOS":
        category = "科学sCMOS"
    elif family == "短波红外":
        category = "SWIR相机"
    elif family == "工业分析":
        category = "工业/分析相机"
    elif family == "多接口HDMI":
        category = "HDMI多接口相机"
    elif family == "自动对焦":
        category = "自动对焦相机"
    elif family == "一体机":
        category = "显微一体机"

    return {
        "model": model,
        "brand": "图谱光电",
        "brand_en": "ToupTek",
        "series": series,
        "category": category,
        "product_name": f"{series} {model}",
        "family": family,
        "sensor": sensor,
        "sensor_raw": sraw or sensor_raw,
        "chip_vendor_guess": vendor,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": mp if mp is not None else parse_mp(res_raw),
        "fps": fps,
        "fps_text": fps_text,
        "interface": iface,
        "lens_mount": mount,
        "url": rec.get("_url"),
        "docs_url": None,
        "source": rec.get("_page_url") or "touptekphotonics.com.cn",
        "status": status,
        "scraped_at": scraped_at,
        "remark": None,
    }


def discover_and_fetch(*, microscopy_only: bool = False) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    series_list = discover_series(microscopy_only=microscopy_only)
    all_recs: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []

    for i, (slug, url, family) in enumerate(series_list, 1):
        print(f"[series] {i}/{len(series_list)} [{family}] {slug}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        safe = re.sub(r"[^\w\-]+", "_", f"{family}_{slug}")[:60]
        (RAW_DIR / f"series_{safe}.html").write_text(
            r.text[:900000], encoding="utf-8", errors="replace"
        )
        recs = parse_series_table(r.text, slug, url, family)
        print(f"  models {len(recs)}", flush=True)
        for rec in recs:
            all_recs.append(rec)
            row = map_row(rec, scraped_at)
            if row:
                rows.append(row)
        time.sleep(0.3)

    (RAW_DIR / "all_spec_blocks.json").write_text(
        json.dumps(all_recs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[fetch] rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_spec_blocks.json"
    if not path.exists():
        raise FileNotFoundError("all_spec_blocks.json missing")
    blocks = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for b in blocks:
        row = map_row(b, scraped_at)
        if row:
            rows.append(row)
    print(f"[cache] {len(blocks)} → {len(rows)}", flush=True)
    return rows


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
                for f in ("res_w", "fps", "interface", "pixel_um", "sensor")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return sorted(best.values(), key=lambda x: (x.get("series") or "", x.get("model") or ""))


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "touptek_cameras.json"
    cpath = CLEAN_DIR / "touptek_cameras.csv"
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


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("chip_vendor_guess", "芯片厂商"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("optical_format", "靶面"),
        ("fps", "帧率"),
        ("fps_text", "帧率原文"),
        ("shutter", "快门"),
        ("color", "颜色"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("status", "状态"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "图谱光电相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1B4F72")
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
    ws.column_dimensions["A"].width = 20

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "杭州图谱光电 ToupTek — 显微/制冷/科学/工业/多接口"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A8"] = "数据来源: touptekphotonics.com.cn"
    ws2["A9"] = "说明: 杭州图谱光电；非福州鑫图、非长光辰芯"
    ws2["A11"] = "产品族"
    for i, (k, v) in enumerate(Counter(r.get("family") for r in rows).most_common(), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "系列(Top)"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(25), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "touptek_cameras.xlsx"
    out2 = DESKTOP / "图谱光电_相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "图谱光电_显微相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="ToupTek Hangzhou cameras")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument(
        "--microscopy-only",
        action="store_true",
        help="only /Microscopy series",
    )
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
        if args.microscopy_only:
            rows = [r for r in rows if r.get("family") == "显微成像"]
    else:
        rows = discover_and_fetch(microscopy_only=args.microscopy_only)
    write_outputs(rows)

    clean = json.loads((CLEAN_DIR / "touptek_cameras.json").read_text(encoding="utf-8"))
    print("[summary] family", Counter(r.get("family") for r in clean).most_common())
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"fps={sum(1 for r in clean if r.get('fps') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} {s.get('res_text')} "
            f"fps={s.get('fps')} {s.get('sensor')} {s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
