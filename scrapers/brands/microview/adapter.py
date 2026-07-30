"""
微视图像 (Microview) area-scan adapter — official product selection + series lists.

Sources:
  https://www.microview.com.cn/index/Project/selection.html?cid=2
  Series: CDF/CDM/CDD/CDZ/CDB serieslist.html?cid=...

Only Microview-brand models (CDF/CDM/CDD/CDZ/CDB). Skip pure agency brands.

Usage:
  python -m scrapers.brands.microview.adapter
  python -m scrapers.brands.microview.adapter --include-offline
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

BASE = "https://www.microview.com.cn"
SELECTION_URL = f"{BASE}/index/Project/selection.html?cid=2"
SERIES_CIDS = {
    "CDF": 1835,
    "CDM": 1836,
    "CDD": 1837,
    "CDZ": 1845,
    "CDB": 1846,
}
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "microview"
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

MODEL_RE = re.compile(
    r"\b(CD[FZMBD]-[A-Z0-9]+(?:-[A-Z0-9]+)+)\b",
    re.I,
)


def http_get(url: str, tries: int = 5, timeout: int = 50) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.6 + i * 0.4)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    for pref in ("CDF", "CDM", "CDD", "CDZ", "CDB", "HKM", "MV"):
        if m.startswith(pref):
            return pref
    mm = re.match(r"([A-Z]+)", m)
    return mm.group(1) if mm else "Microview"


def map_interface(raw: str | None, model: str | None = None) -> str | None:
    blob = f"{raw or ''} {model or ''}".upper()
    low = blob.lower().replace(" ", "")
    raw_s = (raw or "").strip().lower()
    if raw_s in {"u3", "usb3", "usb3.0", "usb 3.0"}:
        return "USB3"
    if raw_s in {"u2", "usb2", "usb2.0"}:
        return "USB2"
    if raw_s in {"gige", "ge", "千兆", "千兆网", "gigabit"}:
        return "GigE"
    if raw_s in {"cl", "cameralink", "camera link"}:
        return "CL"
    if raw_s in {"10g", "10gige"}:
        return "10GigE"
    if "10g" in low or "10gbase" in low or "万兆" in (raw or ""):
        return "10GigE"
    if "5gbase" in low or "5gige" in low:
        return "5GigE"
    if "2.5g" in low:
        return "2.5GigE"
    if "dual" in low and "usb" in low:
        return "Dual-USB3"
    if "usb3" in low or "usb 3" in low or re.search(r"(?<![a-z0-9])u3(?![a-z0-9])", low):
        return "USB3"
    if "usb2" in low or "usb 2" in low or re.search(r"(?<![a-z0-9])u2(?![a-z0-9])", low):
        return "USB2"
    if "camera link" in low or "cameralink" in low or re.search(r"\bCL\b", blob):
        return "CL"
    if "coax" in low or "cxp" in low:
        return "CXP"
    if "gige" in low or "poe" in low or "千兆" in (raw or ""):
        return "GigE"
    # older MVC/HK F = FireWire-ish or USB; MF mono USB historically
    mu0 = (model or "").upper()
    if mu0.startswith("MVC") or mu0.startswith("HK"):
        if "NIR" in mu0:
            return "USB2"
        if mu0.endswith("F") or "MF" in mu0 or "CHC" in mu0 or "CHM" in mu0:
            return "USB2"  # legacy USB2 industrial line in 0531
    # model suffix
    mu = (model or "").upper()
    if "-UM" in mu or "-UC" in mu or re.search(r"-U[MC]\d", mu):
        if "DUAL" in mu or "A25014" in mu:
            return "Dual-USB3"
        return "USB3"
    if "-PGM" in mu or "-PGC" in mu or "-GM" in mu or "-GC" in mu:
        return "GigE"
    if "-CM" in mu and "CDF" not in mu[:4]:
        # CDM-A25011-CM30 Camera Link
        if re.search(r"-CM\d", mu) or mu.endswith("CM30"):
            return "CL"
    if re.search(r"-TM|-TC", mu):
        return "10GigE"
    return None


def map_color(model: str, raw: str | None = None) -> tuple[str | None, str | None]:
    m = (model or "").upper()
    # UM/GM/PGM/TM/CM mono; UC/GC/PGC/TC color
    if re.search(r"-(UC|GC|PGC|TC)\d*", m) or re.search(r"UC\d*$|GC\d*$|PGC\d*$|TC\d*$", m):
        return "Color", "彩色"
    if re.search(r"-(UM|GM|PGM|TM|CM)\d*", m) or re.search(r"UM\d*$|GM\d*$|PGM\d*$|TM\d*$", m):
        # CM can be Camera Link mono on CDM
        return "Mono", "黑白"
    if raw:
        n = normalize_color(raw)
        if n == "Mono":
            return "Mono", "黑白"
        if n == "Color":
            return "Color", "彩色"
        if "黑白" in str(raw):
            return "Mono", "黑白"
        if "彩色" in str(raw):
            return "Color", "彩色"
    return None, None


def split_models(text: str) -> list[str]:
    """Split glued model strings: CDF-A12003-UM23CDF-A12003-UC23."""
    t = text or ""
    # strip Chinese description
    t = re.split(r"[\u4e00-\u9fff]", t)[0]
    # normalize spaces then re-insert split before next CD* series
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"(?<=[A-Z0-9])(CD[FZMBD]-)", r" \1", t, flags=re.I)
    parts = re.findall(r"CD[FZMBD]-[A-Z0-9]+(?:-[A-Z0-9]+)+", t, re.I)
    # drop trailing garbage digits glued from description (e.g. UM302500)
    cleaned: list[str] = []
    for p in parts:
        p = p.upper()
        # trim runaway trailing pure digit groups longer than 4 after interface code
        p = re.sub(r"(?<=[A-Z])(\d{5,})$", "", p)
        if re.match(r"^CD[FZMBD]-[A-Z0-9\-]+$", p):
            cleaned.append(p)
    return cleaned


def parse_product_table(html: str, page_url: str, series_hint: str | None = None) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        hdr = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
        hdr_l = [h.lower() for h in hdr]
        if not any("型号" in h or "model" in h.lower() for h in hdr):
            continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(hdr):
                    if n in h:
                        return i
            return None

        i_model = col("型号", "Model", "model")
        i_res = col("分辨率")
        i_fps = col("帧率")
        i_sensor = col("传感器")
        i_px = col("像元")
        i_iface = col("数据接口", "接口")
        if i_model is None:
            continue

        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_model:
                continue
            model_cell = cells[i_model]
            a = tr.find("a", href=True)
            detail_url = urljoin(BASE, a["href"]) if a else page_url
            models = split_models(model_cell)
            if not models:
                continue

            res_raw = cells[i_res] if i_res is not None and i_res < len(cells) else None
            res_w = res_h = res_text = None
            if res_raw:
                # only first HxV; avoid gluing fps digits from adjacent cells
                mres = re.search(
                    r"(\d{3,5})\s*[×xX*]\s*(\d{3,5})",
                    str(res_raw).replace(",", ""),
                )
                if mres:
                    res_w, res_h = int(mres.group(1)), int(mres.group(2))
                    res_text = f"{res_w}x{res_h}"
                else:
                    res_w, res_h, res_text = parse_resolution_hv(
                        str(res_raw).replace("×", "x").replace("*", "x")
                    )
            fps_cell = cells[i_fps] if i_fps is not None and i_fps < len(cells) else None
            fps = parse_fps(fps_cell)
            sensor_raw = cells[i_sensor] if i_sensor is not None and i_sensor < len(cells) else None
            sensor = None
            vendor = None
            if sensor_raw and sensor_raw.strip():
                sm = re.search(
                    r"(IMX[\w\-]+|GMAX[\w\-]+|CMV[\w\-]+|XGS[\w\-]+|PYTHON[\w\-]+|"
                    r"SC[\w\-]+|GSENSE[\w\-]+)",
                    sensor_raw,
                    re.I,
                )
                sensor = sm.group(1) if sm else sensor_raw.strip().split()[0]
                vendor = guess_sensor_vendor(sensor)
                if sensor and sensor.upper().startswith("XGS"):
                    vendor = "onsemi"
            px = parse_pixel_um(cells[i_px]) if i_px is not None and i_px < len(cells) else None
            iface_raw = cells[i_iface] if i_iface is not None and i_iface < len(cells) else None

            for model in models:
                # only Microview own series
                if not re.match(r"^CD[FZMBD]-", model, re.I):
                    continue
                color, color_zh = map_color(model)
                iface = map_interface(iface_raw, model)
                series = series_hint or series_from_model(model)
                mp = round(res_w * res_h / 1e6, 2) if res_w and res_h else None
                out.append(
                    {
                        "model": model,
                        "brand": "微视",
                        "series": series,
                        "category": series,
                        "product_name": model,
                        "sensor": sensor,
                        "sensor_raw": sensor_raw or None,
                        "chip_vendor_guess": vendor,
                        "res_w": res_w,
                        "res_h": res_h,
                        "res_text": res_text,
                        "pixel_um": px,
                        "optical_format": None,
                        "shutter": None,
                        "color": color,
                        "color_zh": color_zh,
                        "mp": mp,
                        "fps": fps,
                        "interface": iface,
                        "lens_mount": None,
                        "url": detail_url,
                        "docs_url": None,
                        "source": "microview.com.cn",
                        "status": "online_selection",
                        "scraped_at": date.today().isoformat(),
                        "remark": None,
                    }
                )
    return out


def fetch_paginated(url_base: str, max_pages: int = 20, series_hint: str | None = None) -> list[dict[str, Any]]:
    """Fetch page=1..N until empty."""
    all_rows: list[dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        if page == 1 and "page=" not in url_base:
            url = url_base
        elif "page=" in url_base:
            url = re.sub(r"page=\d+", f"page={page}", url_base)
        else:
            sep = "&" if "?" in url_base else "?"
            url = f"{url_base}{sep}page={page}"
            if "#lists" not in url:
                url = url + "#lists"
        print(f"[page] {url}", flush=True)
        r = http_get(url)
        if not r:
            break
        slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-50:]
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        (RAW_DIR / f"page_{slug}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        part = parse_product_table(r.text, url, series_hint=series_hint)
        print(f"  rows={len(part)}", flush=True)
        if not part:
            break
        all_rows.extend(part)
        # stop if no next page link
        if page > 1 and f"page={page + 1}" not in r.text and f"page={page+1}" not in r.text:
            # also Chinese pagination may use only up to N
            soup = BeautifulSoup(r.text, "html.parser")
            links = [a.get("href", "") for a in soup.find_all("a", href=True)]
            if not any(re.search(rf"page={page + 1}\b", L) for L in links):
                break
        time.sleep(0.25)
    return all_rows


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    # 1) main selection (all Microview area in filter table)
    rows.extend(fetch_paginated(SELECTION_URL, max_pages=15))
    # 2) series lists (may overlap)
    for name, cid in SERIES_CIDS.items():
        url = f"{BASE}/index/Project/serieslist.html?cid={cid}"
        rows.extend(fetch_paginated(url, max_pages=10, series_hint=name))
    print(f"[fetch] raw={len(rows)}", flush=True)
    return rows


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
        if not brand or "微视" not in str(brand):
            continue
        model = str(cell(row, "型号") or "").strip()
        if not model:
            continue
        res_raw = cell(row, "分辨率")
        res_w = res_h = res_text = None
        if res_raw is not None:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor else None
        color_raw = cell(row, "颜色")
        color = normalize_color(str(color_raw) if color_raw else None)
        if color is None:
            color, color_zh = map_color(model, str(color_raw) if color_raw else None)
        else:
            color_zh = {"Mono": "黑白", "Color": "彩色"}.get(color, str(color_raw) if color_raw else None)
        out.append(
            {
                "model": model,
                "brand": "微视",
                "series": series_from_model(model),
                "category": "offline_0531",
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": guess_sensor_vendor(sensor_s),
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
                "interface": map_interface(str(cell(row, "接口") or ""), model),
                "lens_mount": None,
                "url": SELECTION_URL,
                "docs_url": None,
                "source": "offline_0531",
                "status": "offline_table",
                "scraped_at": date.today().isoformat(),
                "remark": "from 面阵对比分析表0531",
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {"online_selection": 3, "online_detail": 2, "offline_table": 1}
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
    jpath = CLEAN_DIR / "microview_cameras.json"
    cpath = CLEAN_DIR / "microview_cameras.csv"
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
                "brand": "微视",
                "count": len(rows),
                "source": "microview.com.cn",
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
            write_chips(build_index(with_s), prefix="microview_sensors")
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
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "微视面阵"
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

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "微视图像 (Microview) — 自有品牌工业面阵"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://www.microview.com.cn/ 产品选型 + 系列列表"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "microview_cameras.xlsx"
    out2 = DESKTOP / "微视_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "微视_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="微视 Microview area-scan adapter")
    ap.add_argument("--include-offline", action="store_true")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    args = ap.parse_args()

    rows = fetch_all()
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
    clean = json.loads((CLEAN_DIR / "microview_cameras.json").read_text(encoding="utf-8"))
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
