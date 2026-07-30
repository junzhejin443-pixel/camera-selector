"""
凯视佳 CatchBEST area-scan adapter.

Official site catchbest.com returns 403/TLS errors from this environment.
Sources:
  1) Wayback Machine raw snapshots (id_) of product list pages
  2) Offline 面阵对比分析表0531.xlsx brand=凯视佳

Usage:
  python -m scrapers.brands.catchbest.adapter
  python -m scrapers.brands.catchbest.adapter --offline-only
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
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

WB_TS = "20240521033642"
WB_BASE = f"https://web.archive.org/web/{WB_TS}id_/http://www.catchbest.com"
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "catchbest"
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

# Product listing URLs (area-scan oriented categories)
LIST_PATHS = [
    "/product/",
    "/product/index.php?class1=1&page=2",
    "/product/index.php?class1=1&page=3",
    "/product/index.php?class1=1&page=4",
    "/product/index.php?class1=1&page=5",
    "/product/index.php?class1=1&page=6",
    "/product/index.php?class1=1&page=7",
    "/product/product.php?class2=14",
    "/product/product.php?class2=15",
    "/product/product.php?class2=23",
    "/product/product.php?class2=32",
    "/product/product.php?class2=50",
    "/product/product.php?class2=85",
    "/product/product.php?class2=87",
    "/product/product.php?class2=96",
    "/product/product.php?class2=97",
    "/product/product.php?class2=98",
    "/product/list-14-cn.html",
    "/product/list-22-cn.html",
    "/product/list-23-cn.html",
    "/product/list-86-cn.html",
]


def http_get(url: str, tries: int = 4, timeout: int = 45) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200 and len(r.text) > 2000:
                return r
            last = RuntimeError(f"status {r.status_code} len={len(r.text)}")
        except Exception as e:
            last = e
            time.sleep(0.5 + i * 0.4)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("CB-LGA") or m.startswith("CB-LGA") or "LGA" in m[:8]:
        return "lg"
    if m.startswith("CB-"):
        return "CB"
    if m.startswith("MU3HS"):
        return "MU3HS"
    if m.startswith("MU3HI"):
        return "MU3HI"
    if m.startswith("MU3S"):
        return "MU3S"
    if m.startswith("MU3C"):
        return "MU3C"
    if m.startswith("MU3E"):
        return "MU3E"
    if m.startswith("MU3I"):
        return "MU3I"
    if m.startswith("MU3"):
        return "MU3"
    if m.startswith("MUC"):
        return "MUC"
    if m.startswith("HU3"):
        return "HU3"
    if m.startswith("MG"):
        return "MG"
    pref = re.match(r"([A-Z0-9]+)", m)
    return pref.group(1) if pref else "凯视佳"


def map_interface(raw: str | None, model: str | None = None) -> str | None:
    blob = f"{raw or ''} {model or ''}".upper()
    low = blob.lower().replace(" ", "")
    raw_s = (raw or "").strip().lower()
    if raw_s in {"u3", "usb3", "usb3.0"}:
        return "USB3"
    if raw_s in {"u2", "usb2", "usb2.0"}:
        return "USB2"
    if raw_s in {"gige", "ge", "千兆", "千兆网"}:
        return "GigE"
    if "usb3" in low or "usb 3" in low or re.search(r"(?<![a-z0-9])u3(?![a-z0-9])", low):
        return "USB3"
    if "usb2" in low or "usb 2" in low or re.search(r"(?<![a-z0-9])u2(?![a-z0-9])", low):
        return "USB2"
    if "gige" in low or "千兆" in (raw or ""):
        return "GigE"
    if "cxp" in low or "coax" in low:
        return "CXP"
    if "camera link" in low or re.search(r"\bCL\b", blob):
        return "CL"
    mu = (model or "").upper()
    if mu.startswith(("MU3", "HU3", "CB-")):
        return "USB3"
    if mu.startswith("MUC"):
        return "USB2"
    if mu.startswith("MG"):
        return "GigE"
    return None


def map_color(model: str, text: str | None = None) -> tuple[str | None, str | None]:
    blob = f"{model or ''} {text or ''}"
    if "NIR" in blob.upper() or "近红外" in (text or ""):
        return "NIR", "NIR"
    if "紫外" in (text or "") or "UV" in blob.upper():
        return "UV", "UV"
    m = (model or "").upper()
    if m.endswith("C") or re.search(r"C$", m):
        # avoid false: ...M with C mid
        if re.search(r"[0-9]C$", m) or m.endswith("C"):
            if not m.endswith("M") and re.search(r"C$", m) and not re.search(r"MC$", m):
                # MU3HS230C
                if re.search(r"[MC]$", m):
                    if m.endswith("C"):
                        return "Color", "彩色"
    if m.endswith("M") or re.search(r"[0-9]M$", m):
        return "Mono", "黑白"
    if text:
        if "彩色" in text and "黑白" not in text:
            return "Color", "彩色"
        if "黑白" in text and "彩色" not in text:
            return "Mono", "黑白"
        if "彩色" in text and "黑白" in text:
            return None, None  # multi - expand separately
    n = normalize_color(text)
    if n == "Mono":
        return "Mono", "黑白"
    if n == "Color":
        return "Color", "彩色"
    return None, None


def expand_mc_models(token: str) -> list[str]:
    """MU3S40M/C → [MU3S40M, MU3S40C]; MU3S1201M/1200C → both."""
    t = re.sub(r"\s+", "", token or "")
    t = re.sub(r"\([^)]*\)", "", t)  # drop (SGYYO)
    t = t.replace("（", "(").split("(")[0]
    out: list[str] = []
    # MU3S1201M/1200C
    m = re.match(r"([A-Z0-9]+?)(\d+)(M)/(\d+)(C)$", t, re.I)
    if m:
        pref, d1, _, d2, _ = m.groups()
        out.append(f"{pref}{d1}M".upper())
        out.append(f"{pref}{d2}C".upper())
        return out
    # base M/C
    m = re.match(r"(.+?)M/C$", t, re.I)
    if m:
        base = m.group(1)
        out.append(f"{base}M".upper())
        out.append(f"{base}C".upper())
        return out
    # MU3S1200C/MU3S1201M
    if "/" in t and re.search(r"MU3|CB-|HU3|MUC", t, re.I):
        for part in t.split("/"):
            part = part.strip()
            if re.match(r"^(MU3|CB-|HU3|MUC|MG)", part, re.I):
                out.append(part.upper())
            elif out:
                # incomplete second half
                pref = re.match(r"([A-Z0-9]+?)(\d+)[MC]$", out[0], re.I)
                if pref and re.match(r"^\d+[MC]$", part, re.I):
                    out.append((pref.group(1) + part).upper())
        return [x for x in out if x]
    if re.match(r"^(MU3|CB-|HU3|MUC|MG)[A-Z0-9\-]+$", t, re.I):
        return [t.upper()]
    return []


def parse_listing_line(line: str, url: str) -> list[dict[str, Any]]:
    """Parse product title lines into camera rows."""
    line = re.sub(r"\s+", " ", (line or "").strip())
    if not line or "线阵" in line:
        return []
    # skip pure category headers
    if re.fullmatch(r".*系列.*", line) and "万像素" not in line and "MU3" not in line and "CB-" not in line:
        return []

    rows: list[dict[str, Any]] = []
    # Pattern: MODEL rest...
    # CB-lgA810-48UM 810万像素@48帧 USB3.0工业相机 全局曝光 黑白
    m = re.match(
        r"((?:CB-[A-Za-z0-9\-]+|MU3[A-Za-z0-9/\-]+|HU3[A-Za-z0-9\-]+|MUC[A-Za-z0-9/\-]+))"
        r"(?:\([^)]*\))?\s*(.*)$",
        line,
        re.I,
    )
    model_token = None
    rest = line
    if m:
        model_token = m.group(1)
        rest = m.group(2)
    else:
        # trailing model: ...-HU3HG2500M(GGYYO)
        m2 = re.search(
            r"([A-Z]{2,}\d*[A-Z]*\d+[A-Z0-9\-]*)\s*(?:\([^)]*\))?\s*$",
            line,
            re.I,
        )
        if m2 and re.search(r"MU3|HU3|CB-|MUC", m2.group(1), re.I):
            model_token = m2.group(1)
            rest = line[: m2.start()]

    if not model_token:
        return []

    models = expand_mc_models(model_token)
    models = [m for m in models if "/" not in m and re.match(r"^[A-Z0-9\-]+$", m)]
    if not models:
        return []

    # 万像素
    mp = None
    mm = re.search(r"(\d+(?:\.\d+)?)\s*万像素", rest or line)
    if mm:
        mp = float(mm.group(1)) / 100.0  # 万 → MP? 810万=8.1MP; actually 万像素 means 10k pixels so 810万=8.1MP
        # Chinese industrial: 500万像素 = 5MP, 1200万 = 12MP
        mp = float(mm.group(1)) / 100.0 if float(mm.group(1)) > 50 else float(mm.group(1))
        # wait: 500万 = 5,000,000 = 5MP → divide by 100. 40万=0.4MP → /100. 1200万=12MP → /100.
        mp = float(mm.group(1)) / 100.0

    # fps @ or 帧
    fps = None
    fm = re.search(r"@\s*([\d.]+)(?:/([\d.]+))?\s*帧", rest or line)
    if fm:
        fps = float(fm.group(1))
    else:
        fm = re.search(r"([\d.]+)\s*帧", rest or line)
        if fm:
            fps = float(fm.group(1))

    iface = map_interface(rest or line, models[0])
    shutter = None
    if "全局" in line:
        shutter = "Global"
    elif "卷帘" in line:
        shutter = "Rolling"

    both_colors = "黑白" in line and "彩色" in line
    for model in models:
        if both_colors:
            # model already expanded M and C
            color, color_zh = map_color(model, None)
        else:
            color, color_zh = map_color(model, rest or line)
        # skip line-scan if mentioned with this model only as line
        if "线阵" in line and "面阵" not in line:
            continue
        rows.append(
            {
                "model": model,
                "brand": "凯视佳",
                "series": series_from_model(model),
                "category": series_from_model(model),
                "product_name": model,
                "sensor": None,
                "sensor_raw": None,
                "chip_vendor_guess": None,
                "res_w": None,
                "res_h": None,
                "res_text": None,
                "pixel_um": None,
                "optical_format": None,
                "shutter": shutter,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": iface,
                "lens_mount": None,
                "url": "http://www.catchbest.com/product/",
                "docs_url": None,
                "source": "wayback/catchbest.com/product",
                "status": "online_wayback",
                "scraped_at": date.today().isoformat(),
                "remark": line[:120],
            }
        )
    return rows


def fetch_wayback() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    seen_lines: set[str] = set()
    for path in LIST_PATHS:
        url = WB_BASE + path
        print(f"[wb] {path}", flush=True)
        r = http_get(url)
        if not r:
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", path.lower())[-40:]
        (RAW_DIR / f"wb_{slug}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(r.text, "html.parser")
        text = soup.get_text("\n", strip=True)
        for line in text.splitlines():
            line = line.strip()
            if line in seen_lines:
                continue
            if not re.search(r"CB-|MU3|HU3|MUC|万像素", line, re.I):
                continue
            if "线阵" in line and "面阵" not in line:
                continue
            seen_lines.add(line)
            part = parse_listing_line(line, url)
            rows.extend(part)
        time.sleep(0.2)
    print(f"[wb] raw rows={len(rows)}", flush=True)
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
        if not brand or "凯视佳" not in str(brand):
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
            color_zh = {"Mono": "黑白", "Color": "彩色", "NIR": "NIR"}.get(
                color, str(color_raw) if color_raw else None
            )
        optical = fix_optical_format(cell(row, "光学接口"))
        if optical is None and cell(row, "光学接口") is not None:
            try:
                f = float(cell(row, "光学接口"))
                if abs(f - 2 / 3) < 0.02:
                    optical = '2/3"'
                elif abs(f - 1.1) < 0.05:
                    optical = '1.1"'
                elif abs(f - 1.0) < 0.05:
                    optical = '1"'
                elif abs(f - 1 / 1.2) < 0.02 or abs(f - 0.833) < 0.02:
                    optical = '1/1.2"'
            except (TypeError, ValueError):
                pass

        out.append(
            {
                "model": model,
                "brand": "凯视佳",
                "series": series_from_model(model),
                "category": series_from_model(model),
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": guess_sensor_vendor(sensor_s),
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell(row, "像元大小")),
                "optical_format": optical,
                "shutter": normalize_shutter(cell(row, "曝光模式")),
                "color": color,
                "color_zh": color_zh,
                "mp": parse_mp(cell(row, "像素数")),
                "fps": parse_fps(cell(row, "帧率")),
                "interface": map_interface(str(cell(row, "接口") or ""), model),
                "lens_mount": None,
                "url": "http://www.catchbest.com/product/",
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
    priority = {"offline_table": 3, "online_wayback": 2}
    # Prefer offline when same model (has sensor/res)
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        # normalize CB-LGA vs CB-lgA
        key = key.replace("CB-LGA", "CB-LGA")
        if not key or len(key) < 4:
            continue
        # drop junk
        if key in {"MU3S", "CB-LGA810-48UM-810"}:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        p_new = priority.get(r.get("status") or "", 0)
        p_old = priority.get(prev.get("status") or "", 0)
        score = lambda x: sum(
            1
            for f in ("res_w", "sensor", "fps", "interface", "pixel_um")
            if x.get(f) not in (None, "")
        )
        if p_new > p_old or (p_new == p_old and score(r) > score(prev)):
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
    jpath = CLEAN_DIR / "catchbest_cameras.json"
    cpath = CLEAN_DIR / "catchbest_cameras.csv"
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
                "brand": "凯视佳",
                "count": len(rows),
                "source": "wayback catchbest.com + offline_0531",
                "note": "Official site 403/TLS blocked; used Wayback id_ snapshots",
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
            write_chips(build_index(with_s), prefix="catchbest_sensors")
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
    ws.title = "凯视佳面阵"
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

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "凯视佳 CatchBEST — 工业面阵相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "说明: 官网 403；在线数据来自 Wayback；完整参数优先 0531 离线表"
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
    ws2["J9"] = "数据状态"
    for i, (k, v) in enumerate(Counter(r.get("status") for r in rows).most_common(), 10):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "catchbest_cameras.xlsx"
    out2 = DESKTOP / "凯视佳_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "凯视佳_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="凯视佳 CatchBEST area-scan adapter")
    ap.add_argument("--offline-only", action="store_true")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    args = ap.parse_args()

    rows: list[dict[str, Any]] = []
    if not args.offline_only:
        try:
            rows.extend(fetch_wayback())
        except Exception as e:
            print(f"[wb] failed {e}", flush=True)
    offline = load_offline(args.xlsx)
    rows.extend(offline)
    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "catchbest_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(15))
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
