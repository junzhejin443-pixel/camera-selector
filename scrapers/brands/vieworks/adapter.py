"""
Vieworks area-scan camera adapter — official Camera Finder + series pages.

Primary:
  POST https://vision.vieworks.com/en/camera/finder_result
  camera_type=1 (area scan)

Enrich resolution WxH from series list pages:
  /en/camera/area_scan/{VC,VN,VNP,VP,VQ,VX,VZ}_series

Usage:
  python -m scrapers.brands.vieworks.adapter
  python -m scrapers.brands.vieworks.adapter --allow-offline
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
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://vision.vieworks.com"
FINDER_URL = f"{BASE}/en/camera/finder_result"
SERIES = [
    "VC_series",
    "VN_series",
    "VNP_series",
    "VP_series",
    "VQ_series",
    "VX_series",
    "VZ_series",
]
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "vieworks"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": f"{BASE}/en/camera/finder",
        "Origin": BASE,
    }
)


def http_get(url: str, tries: int = 4, timeout: int = 50) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(1 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def http_post(url: str, data: dict, tries: int = 4) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.post(url, data=data, timeout=60)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(1 + i)
    raise RuntimeError(f"POST failed {url}: {last}")


def norm_model_key(model: str) -> str:
    s = (model or "").upper()
    s = s.replace("×", "X").replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def series_from_model(model: str) -> str:
    m = (model or "").strip().upper()
    m2 = re.match(r"([A-Z]+)", m)
    return m2.group(1) if m2 else "Vieworks"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "coaxpress-over-fiber" in low or "cxp-over-fiber" in low or "cof" in low:
        return "CXP-over-Fiber"
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "cxp" in low or "coax" in low:
        return "CXP"
    if "10gig" in low or "10gige" in low:
        return "10GigE"
    if "5gig" in low:
        return "5GigE"
    if "gigabit" in low or "gige" in low:
        return "GigE"
    if "usb" in low:
        return "USB3"
    if "camera link" in low or low in {"cl"}:
        return "CL"
    return normalize_interface(s) or s


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    if raw:
        s = raw.strip().lower()
        if "polarization" in s or "polar" in s:
            return "Polarization", "偏振"
        if "nir" in s:
            return "NIR", "NIR"
        if "color" in s and "mono" in s:
            return "Mono or Color", "彩色/黑白"
        if "mono" in s:
            return "Mono", "黑白"
        if "color" in s:
            return "Color", "彩色"
        c = normalize_color(raw)
        if c:
            return c, raw.strip()
    mu = (model or "").upper()
    if "M/C" in mu or "M/C" in mu.replace(" ", ""):
        return "Mono or Color", "彩色/黑白"
    if re.search(r"\bNIR\b", mu) or "NIR" in mu:
        return "NIR", "NIR"
    if re.search(r"-C(?:\s|$)", mu) or mu.endswith("C"):
        return "Color", "彩色"
    if re.search(r"-M(?:\s|$)", mu) or " -M " in f" {mu} ":
        return "Mono", "黑白"
    return None, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = (
        str(raw)
        .strip()
        .replace("″", '"')
        .replace("”", '"')
        .replace("㎜", "mm")
        .replace("μ", "u")
    )
    if s.upper() in {"N/A", "NA", "-"}:
        return None
    if re.search(r"mm", s, re.I):
        return re.sub(r"\s+", " ", s)
    # 1.1" / 4/3"
    m = re.search(r"([\d./]+)\s*\"?", s)
    if m and re.fullmatch(r"[\d./]+", m.group(1)):
        return f'{m.group(1)}"'
    return s


def map_mp_from_resolution_cell(raw: str | None) -> float | None:
    if not raw:
        return None
    s = raw.strip().upper().replace(" ", "")
    # 1152MP / 25MP
    m = re.search(r"([\d.]+)\s*MP", s)
    if m:
        return float(m.group(1))
    # already WxH
    w, h, _ = parse_resolution_hv(raw.replace("×", "x").replace("*", "x"))
    if w and h:
        return round(w * h / 1e6, 2)
    return parse_mp(raw)


def extract_sensor(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    if s.upper() in {"N/A", "NA", "-", ""}:
        return None
    s = re.sub(r"^SONY\s+", "", s, flags=re.I).strip()
    s = re.sub(r"\s+", "", s) if re.match(r"IMX", s, re.I) else s
    # keep readable for GMAX etc.
    s = re.sub(r"\s{2,}", " ", s).strip()
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|CMV[\w-]+|PYTHON[\w-]+|"
        r"VITA[\w-]+|CHR[\w-]+|SCG[\w-]+|AR0[\w-]+|EV76[\w-]+|GLT?[\w-]+)",
        s,
        re.I,
    )
    if m:
        return m.group(1)
    return s[:40]


def parse_finder_html(html: str, scraped_at: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, Any]] = []
    for row in soup.select(".tbody .row"):
        cells = row.select(":scope > .cell")
        if len(cells) < 8:
            # fallback: any .cell
            cells = row.select(".cell")
        texts = [c.get_text(" ", strip=True) for c in cells]
        # structure: model, res, fps, iface, color, pixel, optical, sensor, tech
        # first cell may duplicate model via nested span
        model = ""
        a = row.select_one("a")
        if a:
            model = a.get_text(" ", strip=True)
        if not model and texts:
            model = texts[0]
        model = re.sub(r"\s+", " ", model).strip()
        if not model or model.lower() == "model name":
            continue

        # map by class if present
        def cell_class(cls: str) -> str | None:
            el = row.select_one(f".cell.{cls}")
            return el.get_text(" ", strip=True) if el else None

        res_cell = cell_class("w3") or (texts[1] if len(texts) > 1 else None)
        fps_cell = cell_class("w4") or (texts[2] if len(texts) > 2 else None)
        iface_cell = cell_class("w5") or (texts[3] if len(texts) > 3 else None)
        color_cell = cell_class("w6") or (texts[4] if len(texts) > 4 else None)
        pixel_cell = cell_class("w7") or (texts[5] if len(texts) > 5 else None)
        optical_cell = cell_class("w8") or (texts[6] if len(texts) > 6 else None)
        sensor_cell = cell_class("w9") or (texts[7] if len(texts) > 7 else None)
        tech_cell = cell_class("w10") or (texts[8] if len(texts) > 8 else None)

        # strip duplicate model from res_cell if needed
        if res_cell and res_cell == model:
            res_cell = texts[2] if len(texts) > 2 else res_cell

        res_w = res_h = res_text = None
        if res_cell and re.search(r"\d+\s*[x×*]\s*\d+", res_cell, re.I):
            res_w, res_h, res_text = parse_resolution_hv(
                res_cell.replace("×", "x").replace("*", "x")
            )
        mp = map_mp_from_resolution_cell(res_cell)
        if mp is None and res_w and res_h:
            mp = round(res_w * res_h / 1e6, 2)

        sensor = extract_sensor(sensor_cell)
        color, color_zh = map_color(color_cell, model)
        href = a["href"] if a and a.has_attr("href") else None

        rows.append(
            {
                "model": model,
                "brand": "Vieworks",
                "series": series_from_model(model),
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": (sensor_cell or None),
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(pixel_cell),
                "optical_format": map_optical(optical_cell),
                "shutter": None,  # not in finder; fill later if known
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": parse_fps(fps_cell),
                "interface": map_interface(iface_cell),
                "lens_mount": None,
                "technology": (tech_cell or None) if tech_cell and tech_cell != "-" else None,
                "url": href,
                "docs_url": href if href and "download.vieworks" in href else None,
                "source": "vision.vieworks.com/camera/finder_result",
                "status": "online_finder",
                "scraped_at": scraped_at,
                "remark": None,
            }
        )
    return rows


def fetch_finder() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    print(f"[finder] POST {FINDER_URL} camera_type=1", flush=True)
    r = http_post(
        FINDER_URL,
        {
            "camera_type": 1,
            "res_min": 0,
            "res_max": 1500,
            "fr_min": 0,
            "fr_max": 1500,
        },
    )
    (RAW_DIR / "finder_area.html").write_text(r.text, encoding="utf-8", errors="ignore")
    rows = parse_finder_html(r.text, scraped_at)
    print(f"[finder] parsed {len(rows)} models", flush=True)
    return rows


def parse_series_page(html: str, series_name: str) -> dict[str, dict[str, Any]]:
    """Return model_key → {res_w, res_h, res_text, sensor, pixel_um, optical, fps}."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, dict[str, Any]] = {}
    current_iface: str | None = None

    for board in soup.select(".board, [data-role=opTable], .co-siz"):
        # interface section title sometimes in .thead .cell
        thead = board.select_one(".thead .row .cell")
        if thead:
            t = thead.get_text(" ", strip=True)
            if any(
                k in t
                for k in (
                    "Camera Link",
                    "CoaXPress",
                    "GigE",
                    "USB",
                    "10GigE",
                    "5GigE",
                    "Fiber",
                )
            ):
                current_iface = t.split("Click")[0].strip()

        for row in board.select(".tbody .row"):
            cells = row.select(":scope > .cell")
            if len(cells) < 5:
                cells = row.select(".cell")
            if len(cells) < 5:
                continue
            texts = [c.get_text(" ", strip=True) for c in cells]
            a = row.select_one("a")
            model = a.get_text(" ", strip=True) if a else texts[0]
            model = re.sub(r"\s+", " ", model).strip()
            if not model or model.lower() == "model":
                continue
            # expected: model, res, fps, optical, sensor, pixel
            res_raw = texts[1] if len(texts) > 1 else ""
            fps_raw = texts[2] if len(texts) > 2 else ""
            optical = texts[3] if len(texts) > 3 else ""
            sensor = texts[4] if len(texts) > 4 else ""
            pixel = texts[5] if len(texts) > 5 else ""
            res_w = res_h = res_text = None
            if res_raw:
                res_w, res_h, res_text = parse_resolution_hv(
                    res_raw.replace("×", "x").replace("*", "x")
                )
            key = norm_model_key(model)
            out[key] = {
                "model": model,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "fps": parse_fps(fps_raw),
                "optical_format": map_optical(optical),
                "sensor": extract_sensor(sensor),
                "sensor_raw": sensor or None,
                "pixel_um": parse_pixel_um(pixel),
                "interface_hint": map_interface(current_iface) if current_iface else None,
                "series_page": series_name,
            }
    return out


def fetch_series_index() -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for ser in SERIES:
        url = f"{BASE}/en/camera/area_scan/{ser}"
        print(f"[series] GET {ser}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        (RAW_DIR / f"series_{ser}.html").write_text(
            r.text, encoding="utf-8", errors="ignore"
        )
        part = parse_series_page(r.text, ser)
        print(f"  models {len(part)}", flush=True)
        index.update(part)
        time.sleep(0.3)
    return index


def merge_series(
    rows: list[dict[str, Any]], index: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    filled = 0
    for r in rows:
        key = norm_model_key(r["model"])
        # try exact then fuzzy without trailing suffix spacing
        info = index.get(key)
        if not info:
            # collapse spaces
            key2 = re.sub(r"\s+", " ", key)
            info = index.get(key2)
        if not info:
            # try startswith match
            for k, v in index.items():
                if k.startswith(key) or key.startswith(k):
                    info = v
                    break
        if not info:
            continue
        if not r.get("res_w") and info.get("res_w"):
            r["res_w"] = info["res_w"]
            r["res_h"] = info["res_h"]
            r["res_text"] = info["res_text"]
            if not r.get("mp") and info["res_w"] and info["res_h"]:
                r["mp"] = round(info["res_w"] * info["res_h"] / 1e6, 2)
            filled += 1
            r["status"] = "online_finder+series"
        if not r.get("sensor") and info.get("sensor"):
            r["sensor"] = info["sensor"]
            r["sensor_raw"] = info.get("sensor_raw") or r.get("sensor_raw")
            r["chip_vendor_guess"] = guess_sensor_vendor(r["sensor"])
        if not r.get("pixel_um") and info.get("pixel_um"):
            r["pixel_um"] = info["pixel_um"]
        if not r.get("optical_format") and info.get("optical_format"):
            r["optical_format"] = info["optical_format"]
        if not r.get("fps") and info.get("fps"):
            r["fps"] = info["fps"]
        if not r.get("interface") and info.get("interface_hint"):
            r["interface"] = info["interface_hint"]
    print(f"[merge] filled res_w/h for {filled} models from series pages", flush=True)
    return rows


def load_offline(xlsx: Path) -> list[dict[str, Any]]:
    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["总表"]
    it = ws.iter_rows(values_only=True)
    headers = [str(c).strip() if c is not None else "" for c in next(it)]
    idx = {h: i for i, h in enumerate(headers) if h}
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for raw in it:
        brand = raw[idx["品牌"]] if "品牌" in idx else None
        if not brand or str(brand).strip().upper() != "VIEWORKS":
            continue
        promo = raw[idx.get("是否促销", -1)] if "是否促销" in idx else None
        if promo is not None and str(promo).strip() == "是":
            continue
        disc = raw[idx.get("是否停产", -1)] if "是否停产" in idx else None
        if disc is not None and str(disc).strip() == "是":
            continue
        model = str(raw[idx["型号"]] or "").strip()
        if not model:
            continue
        res_raw = raw[idx["分辨率"]] if "分辨率" in idx else None
        res_w = res_h = res_text = None
        if res_raw is not None:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        sensor = str(raw[idx["传感器"]] or "").strip() if "传感器" in idx else None
        color_raw = raw[idx["颜色"]] if "颜色" in idx else None
        color = normalize_color(str(color_raw)) if color_raw else None
        iface = str(raw[idx["接口"]] or "").strip() if "接口" in idx else None
        rows.append(
            {
                "model": model,
                "brand": "Vieworks",
                "series": series_from_model(model),
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": sensor,
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(raw[idx["像元大小"]]) if "像元大小" in idx else None,
                "optical_format": fix_optical_format(raw[idx["光学接口"]])
                if "光学接口" in idx
                else None,
                "shutter": normalize_shutter(
                    str(raw[idx["曝光模式"]]).strip() if "曝光模式" in idx and raw[idx["曝光模式"]] else None
                ),
                "color": color,
                "color_zh": str(color_raw).strip() if color_raw else None,
                "mp": parse_mp(raw[idx["像素数"]]) if "像素数" in idx else None,
                "fps": parse_fps(raw[idx["帧率"]]) if "帧率" in idx else None,
                "interface": map_interface(iface),
                "lens_mount": None,
                "technology": None,
                "url": None,
                "docs_url": None,
                "source": "面阵对比分析表0531.xlsx#总表",
                "status": "offline_0531_fallback",
                "scraped_at": scraped_at,
                "remark": "官网失败时的离线兜底",
            }
        )
    wb.close()
    print(f"[offline] {len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dups = 0
    for r in rows:
        key = norm_model_key(r.get("model") or "")
        if not key:
            continue
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        out.append(r)
    if dups:
        print(f"[dedupe] dropped {dups} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "vieworks_cameras.json"
    cpath = CLEAN_DIR / "vieworks_cameras.csv"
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
                "brand": "Vieworks",
                "count": len(rows),
                "source": rows[0].get("source") if rows else None,
                "scraped_at": rows[0].get("scraped_at") if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_s = [r for r in rows if r.get("sensor")]
        if with_s:
            write_chips(build_index(with_s), prefix="vieworks_sensors")
        else:
            print("[chip] no sensors", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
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
        ("technology", "技术特性"),
        ("url", "资料/下载"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Vieworks面阵"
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows)+1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 28

    src = rows[0].get("source") if rows else ""
    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Vieworks — 面阵工业相机（官网 Camera Finder）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率宽高: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有MP: {sum(1 for r in rows if r.get('mp'))}"
    ws2["A5"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A6"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A7"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A8"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A9"] = f"数据来源: {src}"
    ws2["A11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "vieworks_cameras.xlsx"
    out2 = DESKTOP / "Vieworks_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Vieworks_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Vieworks area-scan from official finder")
    ap.add_argument("--allow-offline", action="store_true")
    ap.add_argument("--offline-only", action="store_true")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    args = ap.parse_args()

    if args.offline_only:
        rows = load_offline(args.xlsx)
    else:
        try:
            rows = fetch_finder()
            index = fetch_series_index()
            rows = merge_series(rows, index)
        except Exception as e:
            print(f"[online] FAILED: {e}", flush=True)
            if args.allow_offline:
                rows = load_offline(args.xlsx)
            else:
                raise SystemExit(
                    "Online failed. Re-run with --allow-offline for 0531 fallback."
                ) from e

    if not rows:
        raise SystemExit("no rows")
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "vieworks_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"mp={sum(1 for r in clean if r.get('mp'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"source={clean[0].get('source') if clean else None}",
        flush=True,
    )


if __name__ == "__main__":
    main()
