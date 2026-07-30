"""
埃科光电 (I-TEK) area-scan camera adapter — official site.

POST https://www.i-tek.cn/list_api_product_camera_area_filter.php
Categories (c_pid=26): c_id 50 / 76 / 157 / 158

Usage:
  python -m scrapers.brands.itek.adapter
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_interface,
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.i-tek.cn"
API_URL = f"{BASE}/list_api_product_camera_area_filter.php"
# 面阵分类：30-2000万 / 2100-5000万 / 5100-7000万 / 亿级
AREA_CATS = [
    (50, "30-2000万像素"),
    (76, "2100-5000万像素"),
    (157, "5100-7000万像素"),
    (158, "亿级像素"),
]
C_PID = 26

RAW_DIR = _ROOT / "storage" / "raw" / "itek"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": BASE,
        "Referer": f"{BASE}/Product/Camera/AreaScanCameras/50",
    }
)


def http_post(data: dict[str, Any], tries: int = 5) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.post(API_URL, data=data, timeout=60)
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            print(f"  retry {i + 1}/{tries} {type(e).__name__}: {e}", flush=True)
            time.sleep(1.2 + i)
    raise RuntimeError(f"POST failed {API_URL}: {last}")


def params_from_item(item: dict[str, Any]) -> dict[str, str]:
    """Merge compare-arr + basic_parameter_field into title→content map."""
    out: dict[str, str] = {}

    arr = item.get("product_compare_parameter_arr")
    if isinstance(arr, list):
        for p in arr:
            if not isinstance(p, dict):
                continue
            t = (p.get("info_title") or "").strip()
            c = (p.get("info_content") or "").strip()
            if t and c:
                out[t] = c
    elif isinstance(item.get("product_compare_parameter"), str):
        try:
            for p in json.loads(item["product_compare_parameter"]):
                t = (p.get("info_title") or "").strip()
                c = (p.get("info_content") or "").strip()
                if t and c:
                    out[t] = c
        except json.JSONDecodeError:
            pass

    bp = item.get("basic_parameter_field")
    if isinstance(bp, str) and bp.strip():
        try:
            bp = json.loads(bp)
        except json.JSONDecodeError:
            bp = None
    if isinstance(bp, dict):
        for v in bp.values():
            if not isinstance(v, dict):
                continue
            t = (v.get("title") or "").strip()
            c = (v.get("content") or "").strip()
            if t and c:
                out[t] = c  # basic overrides / fills
    elif isinstance(bp, list):
        for v in bp:
            if not isinstance(v, dict):
                continue
            t = (v.get("title") or "").strip()
            c = (v.get("content") or "").strip()
            if t and c:
                out[t] = c

    # strip simple HTML
    for k, v in list(out.items()):
        out[k] = re.sub(r"<br\s*/?>", " ", v, flags=re.I)
        out[k] = re.sub(r"<[^>]+>", "", out[k]).strip()
    return out


def pick(params: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in params.items():
            if k == pk or k in pk:
                return pv
    return None


def series_from_model(model: str) -> str:
    m = (model or "").strip().upper()
    # UA0M3AKGV-258S → UA; TS21MCXP12 → TS; TTS101 → TTS
    m2 = re.match(r"([A-Z]+)", m)
    return m2.group(1) if m2 else "I-TEK"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "coaxpress" in low or "cxp" in low:
        if "12" in low:
            return "CXP12"
        if "6" in low:
            return "CXP6"
        return "CXP"
    if "10g" in low or "万兆" in s or "10gige" in low:
        return "10GigE"
    if "gige" in low or "千兆" in s:
        return "GigE"
    if "usb3" in low or "usb 3" in low:
        return "USB3"
    if "usb2" in low:
        return "USB2"
    if "camera link" in low or low in {"cl", "cameralink"}:
        return "CL"
    if "csi" in low:
        return "CSI-2"
    return normalize_interface(s) or s


def map_shutter(sensor_type: str | None, extra: str | None = None) -> str | None:
    text = f"{sensor_type or ''} {extra or ''}"
    low = text.lower()
    if "全局" in text or "global" in low:
        if "rolling" in low or "卷帘" in text:
            return "Global & Rolling"
        return "Global"
    if "卷帘" in text or "rolling" in low:
        return "Rolling"
    return None


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    if raw:
        s = raw.replace("／", "/").replace("\\/", "/")
        if "黑白" in s and "彩色" in s:
            return "Mono or Color", "彩色/黑白"
        if "黑白" in s or "mono" in s.lower():
            return "Mono", "黑白"
        if "彩色" in s or "color" in s.lower():
            return "Color", "彩色"
        if "偏振" in s:
            return "Polarization", "偏振"
        if "nir" in s.lower() or "近红外" in s:
            return "NIR", "NIR"
        if "swir" in s.lower() or "短波" in s:
            return "SWIR", "SWIR"
    mu = (model or "").upper()
    if re.search(r"M/C|/C$", mu) or "M/C" in mu:
        return "Mono or Color", "彩色/黑白"
    if mu.endswith("C") or re.search(r"[-_]C(?:$|[-_])", mu):
        return "Color", "彩色"
    if mu.endswith("M") or re.search(r"[-_]M(?:$|[-_])", mu) or mu.endswith("S"):
        # S often mono SWIR on this site
        return "Mono", "黑白"
    return None, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip().replace("″", '"').replace("”", '"')
    # "4.10 mm" diagonal mm → keep
    if re.search(r"mm", s, re.I):
        return re.sub(r"\s+", " ", s)
    # Type 1/1.8 style
    m = re.search(r"([\d./]+)\s*(?:\"|英寸)?", s)
    if m and re.fullmatch(r"[\d./]+", m.group(1)):
        return f'{m.group(1)}"'
    return s


def map_lens(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    if re.search(r"c\s*[- ]?\s*mount|^c口", s, re.I):
        return "C-mount"
    if re.search(r"cs", s, re.I):
        return "CS-mount"
    if re.search(r"f\s*[- ]?\s*mount|f口", s, re.I):
        return "F-mount"
    if re.search(r"m42", s, re.I):
        return "M42"
    if re.search(r"m58", s, re.I):
        return "M58"
    if re.search(r"m72", s, re.I):
        return "M72"
    if re.search(r"m12|s-mount|s口", s, re.I):
        return "S-mount"
    return s[:40]


def extract_sensor_pn(params: dict[str, str]) -> tuple[str | None, str | None]:
    """Return (pn, raw_type). List API often only has sensor type, not PN."""
    st = pick(params, "传感器类型", "传感器") or ""
    # rare: explicit chip in other fields
    for k, v in params.items():
        if "芯片" in k or "Sensor" in k or "sensor model" in k.lower():
            m = re.search(
                r"(IMX[\w-]+|GMAX[\w-]+|PYTHON[\w-]+|CMV[\w-]+|AR0[\w-]+|GSENSE[\w-]+)",
                v,
                re.I,
            )
            if m:
                return m.group(1), st or v
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|PYTHON[\w-]+|CMV[\w-]+|AR0[\w-]+|GSENSE[\w-]+)",
        st,
        re.I,
    )
    if m:
        return m.group(1), st
    return None, st or None


def map_product(
    item: dict[str, Any],
    cat_id: int,
    cat_label: str,
    scraped_at: str,
) -> dict[str, Any] | None:
    params = params_from_item(item)
    model = pick(params, "型号") or ""
    if not model:
        # fallback from title: "xxx（MODEL）"
        title = item.get("i_title") or ""
        m = re.search(r"[（(]([A-Z0-9][A-Z0-9./_\-]{3,})[）)]", title, re.I)
        model = m.group(1) if m else ""
    model = model.replace("\\/", "/").strip()
    if not model:
        return None

    res_raw = pick(params, "分辨率")
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(
            res_raw.replace("*", "x").replace("×", "x").replace("X", "x")
        )
        if res_w and res_h:
            if res_w > 30000 or res_h > 30000 or res_w * res_h / 1e6 > 500 or res_w < 32:
                res_w = res_h = res_text = None

    pixel = parse_pixel_um(pick(params, "像素大小", "像元"))
    optical = map_optical(pick(params, "光学尺寸", "靶面"))
    fps_raw = pick(params, "最大帧率", "帧率")
    # take first fps number if multi-bit prose
    fps = parse_fps(fps_raw)
    iface = map_interface(pick(params, "数据接口", "接口"))
    sensor_type = pick(params, "传感器类型")
    sensor_pn, sensor_raw = extract_sensor_pn(params)
    shutter = map_shutter(sensor_type, sensor_raw)
    color, color_zh = map_color(pick(params, "图像模式", "颜色"), model)
    # SWIR from band / name
    band = pick(params, "感光波段") or ""
    name = pick(params, "名称") or (item.get("i_title") or "")
    if "短波" in name or "SWIR" in name.upper() or "InGaAs" in (sensor_type or ""):
        if color in (None, "Mono"):
            color, color_zh = "SWIR", "SWIR"
    lens = map_lens(pick(params, "镜头接口", "镜头座"))

    href = item.get("href_url") or ""
    if href and href.startswith("/"):
        url = BASE + href
    elif href:
        url = href
    else:
        iid = item.get("i_id")
        url = f"{BASE}/ProductDetail/{iid}" if iid else None

    mp = round(res_w * res_h / 1e6, 2) if res_w and res_h else None

    return {
        "model": model,
        "brand": "埃科",
        "series": series_from_model(model),
        "product_name": name or item.get("i_title") or model,
        "category": cat_label,
        "sensor": sensor_pn,
        "sensor_raw": sensor_raw or sensor_type,
        "chip_vendor_guess": guess_sensor_vendor(sensor_pn) if sensor_pn else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": fps,
        "interface": iface,
        "lens_mount": lens,
        "spectral_band": band or None,
        "url": url,
        "docs_url": None,
        "product_id": item.get("i_id"),
        "source": "i-tek.cn/list_api_product_camera_area_filter",
        "status": "online_api",
        "scraped_at": scraped_at,
        "remark": None if sensor_pn else "官网列表多为传感器类型，无芯片PN",
    }


def fetch_category(cat_id: int, cat_label: str, scraped_at: str) -> list[dict[str, Any]]:
    first = http_post(
        {
            "page": 1,
            "c_id": cat_id,
            "c_pid": C_PID,
            "resolution_area": "",
            "sensor": "",
            "color": "",
            "frame_rate": "",
            "data_interface": "",
        }
    )
    total = int(first.get("total_count") or 0)
    pages = int(first.get("count_page") or 1)
    print(f"[cat {cat_id}] {cat_label} total={total} pages={pages}", flush=True)

    raw_items: list[dict] = list(first.get("re_data") or [])
    for page in range(2, pages + 1):
        time.sleep(0.35)
        msg = http_post(
            {
                "page": page,
                "c_id": cat_id,
                "c_pid": C_PID,
                "resolution_area": "",
                "sensor": "",
                "color": "",
                "frame_rate": "",
                "data_interface": "",
            }
        )
        batch = msg.get("re_data") or []
        raw_items.extend(batch)
        print(f"  page {page}/{pages} +{len(batch)} cum={len(raw_items)}", flush=True)

    (RAW_DIR / f"cat_{cat_id}.json").write_text(
        json.dumps(raw_items, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    rows: list[dict[str, Any]] = []
    for item in raw_items:
        row = map_product(item, cat_id, cat_label, scraped_at)
        if row:
            rows.append(row)
    return rows


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for cat_id, label in AREA_CATS:
        rows.extend(fetch_category(cat_id, label, scraped_at))
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dups = 0
    for r in rows:
        key = (r.get("model") or "").strip().upper()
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

    jpath = CLEAN_DIR / "itek_cameras.json"
    cpath = CLEAN_DIR / "itek_cameras.csv"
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
                "brand": "埃科",
                "count": len(rows),
                "source": "i-tek.cn",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_sensor = [r for r in rows if r.get("sensor")]
        if with_sensor:
            write_chips(build_index(with_sensor), prefix="itek_sensors")
        else:
            print("[chip] no sensor PN rows — skip chip index", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分辨率档"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器类型原文"),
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
        ("spectral_band", "感光波段"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "埃科面阵"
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
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["E"].width = 28
    ws.column_dimensions["V"].width = 36

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "埃科光电 I-TEK — 面阵工业相机（官网 API）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A7"] = f"有镜头接口: {sum(1 for r in rows if r.get('lens_mount'))}"
    ws2["A8"] = f"有产品页URL: {sum(1 for r in rows if r.get('url'))}"
    ws2["A9"] = "数据来源: www.i-tek.cn list_api_product_camera_area_filter.php"
    ws2["A11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "分辨率档"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "itek_cameras.xlsx"
    out2 = DESKTOP / "埃科_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "埃科_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Scrape I-TEK area-scan cameras").parse_args()
    rows = fetch_all()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "itek_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] shutter", Counter(r.get("shutter") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] category", Counter(r.get("category") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"shutter={sum(1 for r in clean if r.get('shutter'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"sensor_pn={sum(1 for r in clean if r.get('sensor'))} "
        f"lens={sum(1 for r in clean if r.get('lens_mount'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
