"""
凌云光 LUSTER 自有面阵相机 adapter.

Source: WordPress REST API on https://www.lusterinc.com/
  GET /wp-json/wp/v2/{ptype}?brand=170&per_page=100

Only brand-luster products (not JAI/Imperx/Ximea resales).

Usage:
  python -m scrapers.brands.luster.adapter
  python -m scrapers.brands.luster.adapter --from-cache
  python -m scrapers.brands.luster.adapter --include-ir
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
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.lusterinc.com"
LUSTER_BRAND_ID = 170
RAW_DIR = _ROOT / "storage" / "raw" / "luster"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Area / imaging post types that may carry LUSTER SKUs
AREA_PTYPES = [
    "area-scan-camera",
    "high-speed-camera",
    "high-speed-res",
    "smart-camera",
    "prism-camera",
    "high-sensitive",
]
IR_PTYPES = ["infrared-camera"]

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": f"{BASE}/visual-device-category/area-scan-camera/",
    }
)

# Exact key match only (after whitespace strip). Do NOT substring-match —
# e.g. "芯片型号" must not hit "型号" → model.
SPEC_ALIASES = {
    "产品型号": "model",
    "产品名称": "model",
    "型号": "model",
    "model": "model",
    "芯片类型": "chip_type",
    "传感器类型": "chip_type",
    "传感器": "sensor",
    "传感器型号": "sensor",
    "芯片型号": "sensor",
    "芯片": "sensor",
    "sensor": "sensor",
    "快门": "shutter",
    "快门类型": "shutter",
    "数据接口": "interface",
    "接口": "interface",
    "interface": "interface",
    "分辨率": "resolution",
    "resolution": "resolution",
    "彩色/黑白": "color",
    "黑白/彩色": "color",
    "颜色": "color",
    "colour": "color",
    "帧率": "fps",
    "最大帧率": "fps",
    "frame rate": "fps",
    "位深": "bit_depth",
    "像元尺寸": "pixel_um",
    "像素尺寸": "pixel_um",
    "像元": "pixel_um",
    "靶面": "optical",
    "靶面尺寸": "optical",
    "光学尺寸": "optical",
    "芯片尺寸": "optical",
    "像素": "mp",
    "像素数": "mp",
    "镜头接口": "lens_mount",
    "镜头卡口": "lens_mount",
}


def http_get_json(url: str, params: dict[str, Any] | None = None, tries: int = 4) -> tuple[Any, dict[str, str]]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=90)
            if r.status_code == 200:
                return r.json(), {k.lower(): v for k, v in r.headers.items()}
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i * 0.5)
    raise RuntimeError(f"GET JSON failed {url} {params}: {last}")


def fetch_ptype(ptype: str, brand_id: int = LUSTER_BRAND_ID) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for page in range(1, 30):
        data, headers = http_get_json(
            f"{BASE}/wp-json/wp/v2/{ptype}",
            params={"per_page": 100, "page": page, "brand": brand_id},
        )
        if not isinstance(data, list) or not data:
            break
        items.extend(data)
        total = headers.get("x-wp-total")
        print(f"  [{ptype}] page={page} n={len(data)} total={total}", flush=True)
        if len(data) < 100:
            break
        time.sleep(0.15)
    return items


def is_luster_item(it: dict[str, Any]) -> bool:
    brands = it.get("brand") or []
    if LUSTER_BRAND_ID in brands:
        return True
    cl = " ".join(it.get("class_list") or [])
    if "brand-luster" in cl:
        return True
    title = ((it.get("title") or {}).get("rendered") or "")
    return bool(re.search(r"^(LBAS|LB\d{3,}|CB\d{3,}|SH[S0-9]|ST\d{3,}|Med-LBAS)", title, re.I))


def parse_spec_table(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html or "", "html.parser")
    specs: dict[str, str] = {}
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        cells = [c for c in cells if c]
        if len(cells) < 2:
            continue
        key, val = cells[0], cells[1]
        if len(cells) > 2 and len(val) < 2:
            val = " ".join(cells[1:])
        k = re.sub(r"\s+", "", key).strip(":：")
        mapped = SPEC_ALIASES.get(k) or SPEC_ALIASES.get(key.strip())
        if mapped and val and mapped not in specs:
            specs[mapped] = val.strip()
    # also plain text "key\\nvalue" pairs when table missing
    if not specs:
        text = soup.get_text("\n", strip=True)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        i = 0
        while i < len(lines) - 1:
            k = re.sub(r"\s+", "", lines[i]).strip(":：")
            mapped = SPEC_ALIASES.get(k)
            if mapped and mapped not in specs:
                specs[mapped] = lines[i + 1]
                i += 2
            else:
                i += 1
    return specs


def series_from_model(model: str, ptype: str | None = None) -> str:
    m = (model or "").strip().upper().replace(" ", "")
    if m.startswith("MED-LBAS") or m.startswith("MEDLBAS"):
        return "Med-LBAS"
    if m.startswith("LBAS"):
        # LBAS-U3 / LBAS-GE / LBAS-10G
        if "10G" in m or m.startswith("LBAS-10G"):
            return "LBAS-10GigE"
        if re.search(r"LBAS-U3", m) or "-U3" in m:
            return "LBAS-USB3"
        if re.search(r"LBAS-GE", m) or "-GE" in m:
            return "LBAS-GigE"
        if re.search(r"LBAS-CX|LBAS-CXP|LBAS-CL", m):
            return "LBAS-CXP/CL"
        return "LBAS"
    if m.startswith("LB6000") or m.startswith("LB6"):
        return "LB6000"
    if m.startswith("LB"):
        return "LB"
    if m.startswith("CB2000"):
        return "CB2000"
    if m.startswith("CB1000"):
        return "CB1000"
    if m.startswith("CB"):
        return "CB"
    if m.startswith("SHS"):
        return "SHS"
    if m.startswith("SH"):
        return "SH"
    if m.startswith("ST3000") or m.startswith("ST"):
        return "ST3000"
    if ptype == "infrared-camera":
        return "IR"
    if ptype == "high-speed-camera":
        return "高速"
    if ptype == "smart-camera":
        return "智能相机"
    return "LUSTER"


def map_interface(raw: str | None, model: str | None = None) -> str | None:
    raw_s = (raw or "").strip()
    raw_up = raw_s.upper().replace(" ", "")
    blob = f"{raw_s} {model or ''}".upper().replace(" ", "")
    low = f"{raw_s} {model or ''}".lower()

    # Prefer explicit raw text first (order matters: 10G before GigE)
    if re.search(r"10\s*gige|10ge|10\s*gigabit|10000\s*mbit", low) or "10GIGE" in raw_up or "10GE" in raw_up:
        return "10GigE"
    if re.search(r"5\s*gige|5ge", low):
        return "5GigE"
    if (
        "GIGABIT ETHERNET" in raw_up
        or "GIGE" in raw_up
        or "千兆" in raw_s
        or re.search(r"\bPOE\b", raw_s, re.I)
        or raw_up.startswith("GE/")
    ):
        if "10000" not in raw_up and "10GIG" not in raw_up:
            return "GigE"
    if "USB3" in raw_up or "USB 3" in (raw_s.upper()) or raw_up in {"U3", "USB3.0"}:
        return "USB3"
    if "USB2" in raw_up or raw_up in {"U2", "USB2.0"}:
        return "USB2"
    if "CXP-12" in raw_up or "CXP12" in raw_up or "COAXPRESS-12" in raw_up or "COAXPRESS 12" in raw_s.upper():
        return "CXP12"
    if "CXP-6" in raw_up or "CXP6" in raw_up or "COAXPRESS-6" in raw_up:
        return "CXP6"
    if "COAXPRESS" in raw_up or "CXP" in raw_up:
        return "CXP"
    if "CAMERALINK" in raw_up or "CAMERA LINK" in raw_s.upper() or raw_up in {"CL", "BASE", "MEDIUM", "FULL"}:
        return "CL"

    # model heuristics
    mu = (model or "").upper().replace(" ", "")
    if "10G" in mu:
        return "10GigE"
    if re.search(r"-U3", mu):
        return "USB3"
    if re.search(r"-GE", mu):
        return "GigE"
    if re.search(r"-CXP|\-CX\d", mu) or "-CX" in mu:
        return "CXP"
    if re.search(r"-CL", mu):
        return "CL"
    if "GIGE" in blob and "10G" not in blob:
        return "GigE"
    if raw_s:
        # last resort: short raw only
        if len(raw_s) <= 24:
            return raw_s
    return None


def map_shutter(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    if "卷帘" in s or "rolling" in s.lower():
        if "全局" in s or "global" in s.lower():
            return "Global & Rolling"
        return "Rolling"
    if "全局" in s or "global" in s.lower():
        return "Global"
    return normalize_shutter(s) or s


def map_color_raw(raw: str | None, model: str | None = None) -> tuple[str | None, str | None]:
    blob = f"{raw or ''} {model or ''}"
    up = blob.upper()
    if "SWIR" in up or "近红外" in blob or "红外" in (raw or ""):
        if "SWIR" in up:
            return "SWIR", "SWIR"
    if re.search(r"Color\s*/\s*Mono|彩色\s*/\s*黑白|C/M|Mono/Color", blob, re.I):
        return None, None  # expand later
    if "彩色" in blob and "黑白" not in blob:
        return "Color", "彩色"
    if "黑白" in blob and "彩色" not in blob:
        return "Mono", "黑白"
    n = normalize_color(raw)
    if n == "Color":
        return "Color", "彩色"
    if n == "Mono":
        return "Mono", "黑白"
    if n in {"SWIR", "NIR", "UV", "Polarization"}:
        return n, n
    # model suffix
    mu = re.sub(r"\s+", "", (model or "").upper())
    if re.search(r"[0-9]C($|[-_/])", mu) or mu.endswith("C"):
        if not mu.endswith("MC") and re.search(r"C($|[-_])", mu):
            return "Color", "彩色"
    if re.search(r"[0-9]M($|[-_/])", mu) or mu.endswith("M"):
        return "Mono", "黑白"
    return None, None


def parse_pixel(raw: str | None) -> float | None:
    if not raw:
        return None
    s = raw.replace("×", "x").replace("X", "x").replace("*", "x")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:x|×)\s*(\d+(?:\.\d+)?)", s, re.I)
    if m:
        try:
            a, b = float(m.group(1)), float(m.group(2))
            return a if abs(a - b) < 0.01 else a  # square or take first
        except ValueError:
            pass
    return parse_pixel_um(s)


def parse_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    # 1/1.8" or 1"
    m = re.search(r'(\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?)\s*"?', s)
    if m and "/" in m.group(1):
        return fix_optical_format(f'{m.group(1).replace(" ", "")}"') or f'{m.group(1).replace(" ", "")}"'
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*mm", s, re.I)
    if m2:
        return f"{m2.group(1)} mm"
    return fix_optical_format(s) or s[:40]


def expand_cm_models(model: str) -> list[tuple[str, str | None]]:
    """
    Expand C/M or M/C dual SKUs.
    LBAS-U350-74C/M → [(…-74C, Color), (…-74M, Mono)]
    LBAS-U3250-14M/C → same
    LB6000-CX600-1C/M-TF → [(…-1C-TF, Color), (…-1M-TF, Mono)]
    """
    m = re.sub(r"\s+", "", model or "")
    if not m:
        return []
    # ...C/M[-suffix] or ...M/C[-suffix]
    match = re.match(
        r"^(.*?)([0-9A-Za-z]*)(?:C/M|M/C)(?:-([A-Za-z0-9.\-]+))?$",
        m,
        re.I,
    )
    if match:
        prefix, mid, suffix = match.group(1), match.group(2) or "", match.group(3)
        base = f"{prefix}{mid}"
        c = f"{base}C" + (f"-{suffix}" if suffix else "")
        mono = f"{base}M" + (f"-{suffix}" if suffix else "")
        return [(c, "Color"), (mono, "Mono")]
    return [(m, None)]


def looks_like_camera_model(token: str) -> bool:
    t = re.sub(r"\s+", "", token or "")
    if not t:
        return False
    return bool(
        re.match(
            r"^(LBAS|LB\d{3,}|LB6000|CB\d{3,}|SH[S0-9]|ST\d{3,}|Med-?LBAS)",
            t,
            re.I,
        )
    )


def extract_sensor_pn(text: str | None) -> str | None:
    if not text:
        return None
    s = text.strip()
    m_pn = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|PYTHON[\w-]+|CMV[\w-]+|XGS[\w-]+|"
        r"EV[\d\w-]+|AR[\d\w-]+|MT9[\w-]+|NOIP[\w-]+|GSENSE[\w-]+|MCT)",
        s,
        re.I,
    )
    if m_pn:
        return m_pn.group(1)
    return None


def category_from_ptype(ptype: str) -> str:
    return {
        "area-scan-camera": "面阵",
        "high-speed-camera": "高速面阵",
        "high-speed-res": "高速高分辨",
        "infrared-camera": "红外",
        "smart-camera": "智能相机",
        "prism-camera": "棱镜面阵",
        "high-sensitive": "高灵敏",
    }.get(ptype, ptype)


def row_from_item(it: dict[str, Any], today: str) -> list[dict[str, Any]]:
    title = ((it.get("title") or {}).get("rendered") or "").strip()
    # strip HTML entities
    title = BeautifulSoup(title, "html.parser").get_text(" ", strip=True)
    if not title or "系列" == title[-2:]:
        # e.g. SH6-504系列 — keep but clean
        title = title.replace("系列", "").strip() or title
    if not title:
        return []

    html = (it.get("content") or {}).get("rendered") or ""
    specs = parse_spec_table(html)
    model_from_spec = specs.get("model") or ""
    model_from_spec = BeautifulSoup(model_from_spec, "html.parser").get_text(" ", strip=True)
    model_from_spec = re.sub(r"\s+", "", model_from_spec)
    title_compact = re.sub(r"\s+", "", title)

    # Prefer real camera model (title or 产品名称/型号); never use bare chip PN as model
    if looks_like_camera_model(model_from_spec):
        model_raw = model_from_spec
    elif looks_like_camera_model(title_compact):
        model_raw = title_compact
    else:
        model_raw = model_from_spec or title_compact

    ptype = it.get("type") or it.get("_ptype") or ""
    url = it.get("link")

    res_raw = specs.get("resolution") or ""
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(
            res_raw.replace("×", "x").replace("*", "x").replace("X", "x").replace(",", "")
        )
    fps = parse_fps(specs.get("fps") or "")
    pixel = parse_pixel(specs.get("pixel_um"))
    optical = parse_optical(specs.get("optical"))
    # shutter may be in 快门 or embedded in 传感器类型 "CMOS,全局快门"
    shutter = map_shutter(specs.get("shutter"))
    if not shutter and specs.get("chip_type"):
        shutter = map_shutter(specs.get("chip_type"))
    iface = map_interface(specs.get("interface"), model_raw)
    lens = (specs.get("lens_mount") or "").strip() or None
    mp = parse_mp(specs.get("mp") or "")
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    sensor_raw = specs.get("sensor") or specs.get("chip_type")
    sensor = extract_sensor_pn(specs.get("sensor")) or extract_sensor_pn(specs.get("chip_type"))
    if not sensor and sensor_raw:
        sr = sensor_raw.strip()
        generic = re.sub(r"[\s,，/]+", "", sr).upper()
        if re.match(r"^(CMOS|CCD|INGAAS)", generic) or any(
            k in sr for k in ("堆栈", "快门", "全局", "卷帘", "BSI")
        ):
            sensor = None
        elif len(sr) <= 24 and re.search(r"[A-Za-z]{2,}\d", sr):
            sensor = sr
        else:
            sensor = None

    vendor = guess_sensor_vendor(sensor) if sensor else None

    color_hint, _ = map_color_raw(specs.get("color"), model_raw)
    expanded = expand_cm_models(model_raw)
    # if table says Color/Mono but model has no C/M, still one row with unknown color
    if len(expanded) == 1 and color_hint is None:
        raw_c = (specs.get("color") or "")
        if re.search(r"Color\s*/\s*Mono|C/M|彩色.*/.*黑白", raw_c, re.I):
            # try inject C/M into model before last suffix segment
            pass

    rows: list[dict[str, Any]] = []
    for model, color_forced in expanded:
        if color_forced == "Color":
            color, color_zh = "Color", "彩色"
        elif color_forced == "Mono":
            color, color_zh = "Mono", "黑白"
        else:
            color, color_zh = map_color_raw(specs.get("color"), model)
            if ptype == "infrared-camera" and not color:
                color, color_zh = "SWIR" if "SWIR" in (title + str(specs)).upper() else "IR", "红外"

        series = series_from_model(model, ptype)
        # refine interface from expanded model
        iface_m = map_interface(specs.get("interface"), model) or iface

        rows.append(
            {
                "model": model,
                "brand": "凌云光",
                "brand_en": "LUSTER",
                "series": series,
                "category": category_from_ptype(str(ptype)),
                "product_name": title,
                "sensor": sensor,
                "sensor_raw": sensor_raw,
                "chip_vendor_guess": vendor,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text or (f"{res_w}x{res_h}" if res_w and res_h else None),
                "pixel_um": pixel,
                "optical_format": optical,
                "shutter": shutter,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": iface_m,
                "lens_mount": lens,
                "bit_depth": specs.get("bit_depth"),
                "url": url,
                "docs_url": None,
                "source": f"lusterinc.com WP API ({ptype})",
                "status": "online",
                "scraped_at": today,
                "remark": None,
                "wp_id": it.get("id"),
                "wp_type": ptype,
            }
        )
    return rows


def fetch_all(*, include_ir: bool = False, from_cache: bool = False) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = RAW_DIR / "api_luster_all.json"
    today = date.today().isoformat()

    if from_cache and cache_path.exists():
        raw_items = json.loads(cache_path.read_text(encoding="utf-8"))
        print(f"[cache] {len(raw_items)} items", flush=True)
    else:
        ptypes = list(AREA_PTYPES)
        if include_ir:
            ptypes.extend(IR_PTYPES)
        raw_items = []
        for pt in ptypes:
            print(f"[fetch] {pt}", flush=True)
            try:
                items = fetch_ptype(pt)
            except Exception as e:
                print(f"  [warn] {pt}: {e}", flush=True)
                items = []
            for it in items:
                it["_ptype"] = pt
            # brand filter may be ignored by some endpoints — keep only LUSTER
            kept = [it for it in items if is_luster_item(it)]
            print(f"  kept LUSTER {len(kept)}/{len(items)}", flush=True)
            raw_items.extend(kept)
            # save per-type raw
            (RAW_DIR / f"api_{pt}_luster.json").write_text(
                json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        cache_path.write_text(json.dumps(raw_items, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[fetch] total LUSTER items {len(raw_items)}", flush=True)

    rows: list[dict[str, Any]] = []
    for it in raw_items:
        try:
            rows.extend(row_from_item(it, today))
        except Exception as e:
            t = ((it.get("title") or {}).get("rendered") or it.get("id"))
            print(f"[parse-warn] {t}: {e}", flush=True)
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
                for f in ("res_w", "fps", "interface", "optical_format", "color", "sensor", "pixel_um")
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
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "luster_cameras.json"
    cpath = CLEAN_DIR / "luster_cameras.csv"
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

    (RAW_DIR / "import_meta.json").write_text(
        json.dumps(
            {
                "brand": "LUSTER",
                "brand_zh": "凌云光",
                "count": len(rows),
                "source": "lusterinc.com WP REST brand=170",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_s = [
            r
            for r in rows
            if r.get("sensor") and str(r["sensor"]).upper() not in {"CMOS", "CCD"}
        ]
        if with_s:
            write_chips(build_index(with_s), prefix="luster_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("chip_vendor_guess", "芯片厂家猜测"),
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
        ("bit_depth", "位深"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "凌云光面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1A5276")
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
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["V"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "凌云光 LUSTER — 自有工业面阵相机（不含代理品牌 JAI/Imperx/Ximea 等）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A6"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = "数据来源: https://www.lusterinc.com/ WP REST brand=LUSTER"
    ws2["A10"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G10"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 11):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J10"] = "分类分布"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 11):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "luster_cameras.xlsx"
    out2 = DESKTOP / "凌云光_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "凌云光_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="LUSTER 凌云光 area-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--include-ir", action="store_true", help="include CB infrared series")
    args = ap.parse_args()

    # CB infrared is LUSTER own — include by default
    rows = fetch_all(include_ir=True, from_cache=args.from_cache)
    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} "
        f"res={sum(1 for r in rows if r.get('res_w'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))} "
        f"fps={sum(1 for r in rows if r.get('fps') is not None)} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"pixel={sum(1 for r in rows if r.get('pixel_um'))} "
        f"sensor={sum(1 for r in rows if r.get('sensor'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    print("[cat]", Counter(r.get("category") for r in rows).most_common(), flush=True)
    if rows:
        print("[sample]", rows[0].get("model"), rows[0].get("res_text"), rows[0].get("interface"), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
