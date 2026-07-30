"""
Mikrotron EoSens high-speed area-scan adapter.

Mikrotron is now under Allied Vision. Official model data is in AV Camera Selector:

  GET .../camera-selector-area-scan/cameradata
  → filter productFamilyName == EoSens (area-scan)

Optional: merge offline CAMMC* order codes from 0531 via --include-offline.

Usage:
  python -m scrapers.brands.mikrotron.adapter
  python -m scrapers.brands.mikrotron.adapter --include-offline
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
from openpyxl import Workbook, load_workbook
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

BASE = "https://www.alliedvision.com"
CAMERA_DATA_URL = (
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/cameradata"
)
ST1_URL = "https://www.1stvision.com/cameras/family/Mikrotron/EoSens-cameras"
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "mikrotron"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        "Referer": f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan",
    }
)


def http_get_json(url: str, tries: int = 5, timeout: int = 70) -> Any:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(1.2 + i)
    raise RuntimeError(f"GET JSON failed {url}: {last}")


def extract_sensor_pn(sensor: str | None) -> str | None:
    if not sensor:
        return None
    s = sensor.strip()
    s2 = re.sub(r"(LUPA)\s+(\d)", r"LUPA\2", s, flags=re.I)
    s2 = re.sub(r"(LUX)\s+(\d)", r"LUX\2", s2, flags=re.I)
    s2 = re.sub(r"(GSPRINT|Gsprint)\s+(\d)", r"GSPRINT\2", s2, flags=re.I)
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|PYTHON[\w-]+|LUX\d[\w-]*|"
        r"LUPA[\w-]+|AM\d+[\w-]*|CMV[\w-]+|NOIL[\w-]+|XGS[\w-]+)",
        s2,
        re.I,
    )
    if m:
        pn = m.group(1)
        if re.match(r"(?i)^gsprint", pn):
            return "GSPRINT" + re.sub(r"(?i)^gsprint", "", pn)
        return pn
    parts = s.split()
    if len(parts) >= 2:
        return parts[-1]
    return s


def map_interface(raw: str | None, series: str | None, model: str | None) -> str | None:
    blob = f"{raw or ''} {series or ''} {model or ''}".upper()
    low = blob.lower().replace(" ", "").replace("-", "")
    if "fiber" in low or "cof" in low:
        return "CXP-over-Fiber"
    if "cxp12" in low or "cx12" in low or "coaxpress-12" in low or "coaxpress12" in low:
        return "CXP12"
    if "cxp6" in low or "cx6" in low or "coaxpress-6" in low or "coaxpress6" in low:
        return "CXP6"
    if "cxp5" in low or "cx5" in low or "mcx5" in low:
        return "CXP6"  # 3.0MCX5 is CXP 6.25G family
    if "cameralink" in low or re.search(r"\bCL\b", blob) or "MCL" in (model or "").upper():
        return "CL"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    return None


def map_shutter(raw: Any) -> str | None:
    if not raw:
        return None
    items = raw if isinstance(raw, list) else [raw]
    labels = [str(x).lower() for x in items if x]
    if any("global" in x for x in labels):
        return "Global"
    if any("rolling" in x for x in labels):
        return "Rolling"
    return normalize_shutter(" ".join(labels))


def map_color(chroma: str | None, spectrum: Any, model: str | None) -> tuple[str | None, str | None]:
    specs = []
    if isinstance(spectrum, list):
        specs = [str(x).lower() for x in spectrum]
    elif spectrum:
        specs = [str(spectrum).lower()]
    joined = " ".join(specs)
    if "swir" in joined:
        return "SWIR", "SWIR"
    if "uv" in joined and "visible" not in joined:
        return "UV", "UV"
    cl = (chroma or "").strip().lower()
    if cl in {"mono", "monochrome"}:
        return "Mono", "黑白"
    if cl in {"color", "colour"}:
        return "Color", "彩色"
    # model: ...MCX... mono, ...CCX... color
    mu = (model or "").upper()
    if re.search(r"\dC(?:CX|CL)", mu) or "CCX" in mu:
        return "Color", "彩色"
    if re.search(r"\dM(?:CX|CL)", mu) or "MCX" in mu or "MCL" in mu:
        return "Mono", "黑白"
    n = normalize_color(chroma)
    if n == "Mono":
        return "Mono", "黑白"
    if n == "Color":
        return "Color", "彩色"
    return n, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    if re.fullmatch(r"[\d./]+", s):
        return f'{s}"'
    if re.search(r"mm", s, re.I):
        return s
    return fix_optical_format(s) or s


def series_from_model(model: str, series_api: str | None = None) -> str:
    if series_api:
        # shorten
        s = series_api.replace("EoSens ", "").strip()
        if s:
            return s
    m = (model or "").upper()
    if "CREATION" in m:
        return "Creation CXP12"
    if "CX12" in m or "CCX12" in m or "MCX12" in m:
        return "CoaXPress-12"
    if "CX6" in m or "MCX6" in m or "MCX5" in m:
        return "CoaXPress-6"
    if "CL" in m or "MCL" in m:
        return "Camera Link"
    return "EoSens"


def map_eosens_camera(cam: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    if (cam.get("sensorType") or "").lower() not in {"area-scan", "area", ""}:
        # still accept if EoSens family and has 2D res
        if (cam.get("productFamilyName") or "") != "EoSens":
            return None
    model = (cam.get("model") or "").strip()
    if not model or not model.upper().startswith("EOSENS"):
        if (cam.get("productFamilyName") or "") != "EoSens":
            return None
        if not model:
            return None

    res_w = cam.get("resolutionH")
    res_h = cam.get("resolutionV")
    try:
        res_w = int(res_w) if res_w is not None else None
        res_h = int(res_h) if res_h is not None else None
    except (TypeError, ValueError):
        res_w = res_h = None

    sensor = extract_sensor_pn(cam.get("sensor"))
    vendor = guess_sensor_vendor(sensor)
    if sensor and sensor.upper().startswith("AM"):
        vendor = "Luxima/Alexima"
    if sensor and sensor.upper().startswith("LUX"):
        vendor = "Luxima/Alexima"
    if sensor and sensor.upper().startswith("LUPA"):
        vendor = "onsemi"
    if sensor and sensor.upper().startswith("GSPRINT"):
        vendor = "Gpixel"

    series_api = (cam.get("productSeriesName") or "").strip() or None
    series = series_from_model(model, series_api)
    color, color_zh = map_color(cam.get("chroma"), cam.get("spectrum"), model)
    iface = map_interface(cam.get("interface"), series_api, model)
    fps = parse_fps(cam.get("framerate"))
    pixel = parse_pixel_um(cam.get("pixelSize"))
    optical = map_optical(cam.get("sensorSize"))
    shutter = map_shutter(cam.get("shutter"))
    mp = cam.get("resolutionMP")
    try:
        mp = float(mp) if mp is not None else None
    except (TypeError, ValueError):
        mp = None
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    link = cam.get("productSeriesPageLink") or ""
    if link.startswith("/"):
        url = BASE + link
    elif link:
        url = link
    else:
        url = f"{BASE}/en/products/area-scan-cameras/eosens-cameras"

    # lens mount from model suffix -CM -FM -M42 -M58 -FF
    mount = None
    mm = re.search(r"-(CM|FM|M42|M58|FF|M72)$", model, re.I)
    if mm:
        mount = {
            "CM": "C-mount",
            "FM": "F-mount",
            "M42": "M42",
            "M58": "M58",
            "FF": "F-mount",
            "M72": "M72",
        }.get(mm.group(1).upper(), mm.group(1))

    return {
        "model": model,
        "brand": "Mikrotron",
        "series": series,
        "product_family": "EoSens",
        "category": series_api or "EoSens",
        "product_name": model,
        "sensor": sensor,
        "sensor_raw": cam.get("sensor"),
        "chip_vendor_guess": vendor,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": f"{res_w}x{res_h}" if res_w and res_h else None,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": fps,
        "interface": iface,
        "lens_mount": mount,
        "url": url,
        "docs_url": None,
        "product_id": cam.get("id"),
        "source": "alliedvision.com/cameradata (EoSens/Mikrotron)",
        "status": "online_selector",
        "scraped_at": scraped_at,
        "remark": "Mikrotron EoSens under Allied Vision catalog",
    }


def fetch_online() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[api] GET {CAMERA_DATA_URL}", flush=True)
    data = http_get_json(CAMERA_DATA_URL)
    (RAW_DIR / "cameradata.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    cams = data.get("cameras") or []
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for cam in cams:
        fam = (cam.get("productFamilyName") or "").strip()
        model = (cam.get("model") or "").strip()
        if fam != "EoSens" and not model.upper().startswith("EOSENS"):
            continue
        if (cam.get("sensorType") or "").lower() not in {"area-scan", "area"}:
            # EoSens should be area; skip others
            if (cam.get("sensorType") or "").lower() not in {"", "area-scan", "area"}:
                continue
        row = map_eosens_camera(cam, scraped_at)
        if row:
            rows.append(row)
    print(f"[api] eosens area={len(rows)} (from {len(cams)} total cameras)", flush=True)
    return rows


def scrape_1stvision_optional() -> list[dict[str, Any]]:
    """Optional cross-check table; not required if API works."""
    try:
        from bs4 import BeautifulSoup

        r = SESSION.get(ST1_URL, timeout=45)
        if r.status_code != 200:
            return []
        (RAW_DIR / "1stvision_eosens.html").write_text(
            r.text, encoding="utf-8", errors="ignore"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        out: list[dict[str, Any]] = []
        for table in soup.find_all("table"):
            rows = table.find_all("tr")
            if len(rows) < 2:
                continue
            hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
            if not any("model" in h for h in hdr):
                continue

            def col(*names: str) -> int | None:
                for n in names:
                    for i, h in enumerate(hdr):
                        if n in h:
                            return i
                return None

            i_model = col("model")
            i_iface = col("interface")
            i_res = col("resolution")
            i_fps = col("frame rate", "fps")
            i_sensor = col("sensor")
            i_fmt = col("format")
            i_px = col("pixel")
            if i_model is None:
                continue
            for tr in rows[1:]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if len(cells) <= i_model:
                    continue
                model = cells[i_model].strip()
                if not model.upper().startswith("EOSENS"):
                    continue
                model = model.replace(" ", "")
                # insert space style? keep compact like API without mounts
                a = tr.find("a", href=True)
                href = a["href"] if a and not a["href"].startswith("javascript") else ST1_URL
                if href.startswith("/"):
                    href = "https://www.1stvision.com" + href
                res_raw = cells[i_res] if i_res is not None and i_res < len(cells) else None
                res_w = res_h = res_text = None
                if res_raw:
                    res_w, res_h, res_text = parse_resolution_hv(
                        res_raw.replace("×", "x")
                    )
                sensor_raw = cells[i_sensor] if i_sensor is not None and i_sensor < len(cells) else None
                sensor = extract_sensor_pn(sensor_raw)
                fps = parse_fps(cells[i_fps]) if i_fps is not None and i_fps < len(cells) else None
                iface = map_interface(
                    cells[i_iface] if i_iface is not None and i_iface < len(cells) else None,
                    None,
                    model,
                )
                color, color_zh = map_color(None, None, model)
                # color from spectrum icons: empty text — use model
                optical = map_optical(
                    cells[i_fmt] if i_fmt is not None and i_fmt < len(cells) else None
                )
                px = parse_pixel_um(
                    cells[i_px] if i_px is not None and i_px < len(cells) else None
                )
                out.append(
                    {
                        "model": model,
                        "brand": "Mikrotron",
                        "series": series_from_model(model),
                        "product_family": "EoSens",
                        "category": "1stVision",
                        "product_name": model,
                        "sensor": sensor,
                        "sensor_raw": sensor_raw,
                        "chip_vendor_guess": guess_sensor_vendor(sensor),
                        "res_w": res_w,
                        "res_h": res_h,
                        "res_text": res_text,
                        "pixel_um": px,
                        "optical_format": optical,
                        "shutter": "Global",
                        "color": color,
                        "color_zh": color_zh,
                        "mp": round(res_w * res_h / 1e6, 2) if res_w and res_h else None,
                        "fps": fps,
                        "interface": iface,
                        "lens_mount": None,
                        "url": href,
                        "docs_url": None,
                        "product_id": None,
                        "source": "1stvision.com/Mikrotron/EoSens",
                        "status": "online_distributor",
                        "scraped_at": date.today().isoformat(),
                        "remark": "1stVision cross-check",
                    }
                )
        print(f"[1stvision] rows={len(out)}", flush=True)
        return out
    except Exception as e:
        print(f"[1stvision] skip {e}", flush=True)
        return []


def load_offline(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    wb = load_workbook(path, data_only=True)
    ws = wb["总表"] if "总表" in wb.sheetnames else wb.active
    hdr = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    idx = {str(h).strip(): i for i, h in enumerate(hdr) if h}

    def cell(row: tuple, key: str) -> Any:
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else None

    out: list[dict[str, Any]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        brand = cell(row, "品牌")
        if not brand or "mikrotron" not in str(brand).lower():
            continue
        model = str(cell(row, "型号") or "").strip()
        if not model:
            continue
        res_raw = cell(row, "分辨率")
        res_w = res_h = res_text = None
        if res_raw:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        color_raw = cell(row, "颜色")
        color = normalize_color(str(color_raw) if color_raw else None)
        color_zh = {"Mono": "黑白", "Color": "彩色"}.get(color or "", str(color_raw) if color_raw else None)
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor else None
        vendor = guess_sensor_vendor(sensor_s)
        su = (sensor_s or "").upper()
        if su.startswith("LUPA") or su.startswith("PYTHON"):
            vendor = "onsemi"
        elif su.startswith("LUX") or su.startswith("AM"):
            vendor = "Luxima/Alexima"
        elif su.startswith("GSPRINT") or su.startswith("GMAX"):
            vendor = "Gpixel"
        iface_raw = str(cell(row, "接口") or "")
        out.append(
            {
                "model": model,
                "brand": "Mikrotron",
                "series": "CAMMC" if model.upper().startswith("CAMMC") else series_from_model(model),
                "product_family": "EoSens",
                "category": "offline_0531",
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": vendor,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell(row, "像元大小")),
                "optical_format": fix_optical_format(cell(row, "光学接口")),
                "shutter": normalize_shutter(cell(row, "曝光模式")),
                "color": color,
                "color_zh": color_zh,
                "mp": parse_mp(cell(row, "像素数")),
                "fps": parse_fps(cell(row, "帧率")),
                "interface": map_interface(iface_raw, None, model),
                "lens_mount": None,
                "url": f"{BASE}/en/products/area-scan-cameras/eosens-cameras",
                "docs_url": None,
                "product_id": None,
                "source": "offline_0531",
                "status": "offline_table",
                "scraped_at": date.today().isoformat(),
                "remark": "CAMMC order code / legacy row from 0531",
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {
        "online_selector": 3,
        "online_distributor": 2,
        "offline_table": 1,
    }
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        if priority.get(r.get("status") or "", 0) > priority.get(prev.get("status") or "", 0):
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
    jpath = CLEAN_DIR / "mikrotron_cameras.json"
    cpath = CLEAN_DIR / "mikrotron_cameras.csv"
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
                "brand": "Mikrotron",
                "count": len(rows),
                "source": "alliedvision.com cameradata EoSens",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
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
            write_chips(build_index(with_s), prefix="mikrotron_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("product_family", "产品族"),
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
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Mikrotron面阵"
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
    ws.column_dimensions["A"].width = 26

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Mikrotron EoSens — 高速工业面阵（Allied Vision 目录）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: alliedvision.com Camera Selector (productFamily=EoSens)"
    ws2["A8"] = "说明: Mikrotron 并入 Allied Vision；品牌字段保留 Mikrotron"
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

    out1 = CLEAN_DIR / "mikrotron_cameras.xlsx"
    out2 = DESKTOP / "Mikrotron_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Mikrotron_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Mikrotron EoSens from AV cameradata")
    ap.add_argument(
        "--include-offline",
        action="store_true",
        help="merge CAMMC* rows from 面阵对比分析表0531",
    )
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    ap.add_argument("--with-1stvision", action="store_true", help="also scrape 1stVision table")
    args = ap.parse_args()

    rows = fetch_online()
    if args.with_1stvision:
        dist = scrape_1stvision_optional()
        # only add models not already present (no mount suffix variants usually)
        keys = {re.sub(r"\s+", "", (r.get("model") or "").upper()) for r in rows}
        for r in dist:
            k = re.sub(r"\s+", "", (r.get("model") or "").upper())
            if k not in keys:
                rows.append(r)
    if args.include_offline:
        offline = load_offline(args.xlsx)
        online_keys = {re.sub(r"\s+", "", (r.get("model") or "").upper()) for r in rows}
        extra = [
            r
            for r in offline
            if re.sub(r"\s+", "", (r.get("model") or "").upper()) not in online_keys
        ]
        print(f"[offline] extra={len(extra)}", flush=True)
        rows.extend(extra)

    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "mikrotron_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] status", Counter(r.get("status") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps') is not None)} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
