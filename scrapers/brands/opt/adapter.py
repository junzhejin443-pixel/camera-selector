"""
OPT (奥普特) industrial area-scan adapter.

Source:
  https://www.optmv.com/product/camera.html
  POST /Ajax/AjaxHandler_OPT.ashx  cmd=xxglq_xjxx_searchlist
  (params TDES-encrypted with site Ajax/TDES.js via Node)

Series: CC1 / CH1 / CM1 (excludes CL1 line-scan)

Usage:
  python -m scrapers.brands.opt.adapter
  python -m scrapers.brands.opt.adapter --from-cache
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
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

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.optmv.com"
CAMERA_URL = f"{BASE}/product/camera.html"
AJAX = f"{BASE}/Ajax/AjaxHandler_OPT.ashx"
TDES_URL = f"{BASE}/Ajax/TDES.js"
RAW_DIR = _ROOT / "storage" / "raw" / "opt"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Area-scan series ids (exclude CL1 line-scan 253591)
AREA_SERIES_IDS = "(788,307,379481)"
PLEASE = "请选择"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": CAMERA_URL,
        "Origin": BASE,
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
)

_TDES_READY = False


def ensure_tdes_js() -> Path:
    path = RAW_DIR / "TDES.js"
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 1000:
        return path
    r = SESSION.get(TDES_URL, timeout=40)
    r.raise_for_status()
    path.write_text(r.text, encoding="utf-8", errors="replace")
    return path


def tdes_encrypt(value: str) -> str:
    global _TDES_READY
    tdes_path = ensure_tdes_js()
    code = (
        "const fs=require('fs');const vm=require('vm');"
        f"const code=fs.readFileSync({json.dumps(str(tdes_path))},'utf8');"
        "const sb={console};sb.window=sb;sb.global=sb;sb.self=sb;"
        "vm.createContext(sb);vm.runInContext(code,sb,{timeout:3000});"
        f"process.stdout.write(sb.TDES.encrypt({json.dumps(value)}));"
    )
    r = subprocess.run(
        ["node", "-e", code],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if r.returncode != 0:
        raise RuntimeError(f"TDES encrypt failed: {r.stderr}")
    _TDES_READY = True
    return r.stdout.strip()


def js_unescape(s: str) -> str:
    s = re.sub(r"%u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
    return s


def extract_ajax_field(msg: str, name: str) -> str:
    m = re.search(rf"{name}:\s*'((?:\\'|[^'])*)'", msg)
    if not m:
        m = re.search(rf'{name}:\s*"((?:\\"|[^"])*)"', msg)
    if not m:
        return ""
    return js_unescape(m.group(1).replace("\\'", "'").replace('\\"', '"'))


def post_search(page: int, series_ids: str = AREA_SERIES_IDS) -> tuple[str, str]:
    fields = {
        "id": series_ids,
        "xp": PLEASE,
        "fbl": PLEASE,
        "xpcc": PLEASE,
        "zl": PLEASE,
        "xpkhz": PLEASE,
        "sjjk": PLEASE,
        "ys": PLEASE,
        "gxjk": PLEASE,
        "page": str(page),
    }
    parts = ["cmd=xxglq_xjxx_searchlist"]
    for k, v in fields.items():
        parts.append(f"{k}={tdes_encrypt(v)}")
    r = SESSION.post(AJAX, data="&".join(parts), timeout=90)
    if r.status_code != 200:
        print(f"[warn] page {page} status={r.status_code}", flush=True)
        return "", ""
    return extract_ajax_field(r.text, "list"), extract_ajax_field(r.text, "page")


def series_from_text(series: str | None, model: str | None = None) -> str:
    s = f"{series or ''} {model or ''}".upper()
    if "CC1" in s:
        return "CC1"
    if "CH1" in s:
        return "CH1"
    if "CM1" in s:
        return "CM1"
    if "CL1" in s:
        return "CL1"
    m = re.search(r"OPT-([A-Z0-9]+)-", (model or "").upper())
    if m:
        return m.group(1)
    return "OPT"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.lower().replace(" ", "")
    if "coax" in s or "cxp" in s:
        return "CXP"
    if "cameralink" in s or "camera link" in raw.lower() or re.search(r"\bcl\b", s):
        return "CL"
    if "10gig" in s or "10ge" in s or "10gige" in s or "sfp+" in s:
        return "10GigE"
    if "5gig" in s or "5gige" in s:
        return "5GigE"
    if "usb3" in s or "usb 3" in raw.lower():
        return "USB3"
    if "usb2" in s:
        return "USB2"
    if "gige" in s or "千兆" in raw:
        return "GigE"
    return raw.strip() or None


def map_color(model: str, series: str | None = None) -> tuple[str | None, str | None]:
    m = (model or "").upper()
    # OPT-CC1-M016-... / OPT-CM1-S013-...
    if re.search(r"-S\d{2,}", m) or "SWIR" in m or "INGAAS" in m:
        return "SWIR", "SWIR"
    if re.search(r"-M\d{2,}", m) or re.search(r"-M[0-9]", m):
        return "Mono", "黑白"
    if re.search(r"-C\d{2,}", m) or re.search(r"-C[0-9]", m):
        return "Color", "彩色"
    if "-M" in m:
        return "Mono", "黑白"
    if "-C" in m:
        return "Color", "彩色"
    return None, None


def map_shutter_from_model(model: str, series: str | None = None) -> str | None:
    """Infer from series marketing: CH1 global, CC1 mixed — leave None if unknown."""
    s = (series or "").upper()
    m = (model or "").upper()
    # suffix letters sometimes encode rolling/global; not reliable enough
    if s == "CH1":
        return "Global"
    return None


def parse_optical(size: str | None) -> str | None:
    if not size:
        return None
    t = size.replace("″", '"').replace("＂", '"').replace("''", '"').strip()
    # 1/2.9″ or 1.1″ or 29.9 mm × 22.4 mm
    m = re.search(r"(\d+\s*/\s*\d+(?:\.\d+)?)", t)
    if m:
        return fix_optical_format(re.sub(r"\s+", "", m.group(1)))
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*[\"″]", t)
    if m2:
        return fix_optical_format(m2.group(1))
    m3 = re.search(r"(\d+(?:\.\d+)?)\s*mm", t, re.I)
    if m3:
        return f"{m3.group(1)}mm"
    return fix_optical_format(t) if t else None


def parse_list_html(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup("<table>" + html + "</table>", "html.parser")
    out: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for tr in soup.find_all("tr"):
        cells: dict[str, str] = {}
        url = None
        for td in tr.find_all("td"):
            key = (td.get("data-title") or "").strip()
            val = td.get_text(" ", strip=True)
            a = td.find("a", href=True)
            if a:
                url = urljoin(BASE, a["href"])
                if not val:
                    val = a.get_text(" ", strip=True)
            if key:
                cells[key] = val
        model = cells.get("型号") or ""
        if not model or not re.search(r"OPT-", model, re.I):
            continue
        # skip pure line-scan series if any
        series_raw = cells.get("系列") or ""
        if "线阵" in series_raw or "CL1" in series_raw.upper():
            continue

        series = series_from_text(series_raw, model)
        res_raw = cells.get("分辨率") or ""
        res_w = res_h = res_text = None
        if res_raw:
            res_w, res_h, res_text = parse_resolution_hv(
                res_raw.replace("×", "x").replace("*", "x").replace(",", "")
            )
        fps = parse_fps(cells.get("帧率（fps）") or cells.get("帧率") or "")
        mp = None
        if res_w and res_h:
            mp = round(res_w * res_h / 1e6, 2)
        # also from model OPT-CC1-M016 → 1.6MP hint
        m_mp = re.search(r"-[MC](\d{3,4})-", model, re.I)
        if mp is None and m_mp:
            n = int(m_mp.group(1))
            mp = n / 100 if n >= 100 else float(n)

        chip = cells.get("芯片") or ""
        sensor = None
        sensor_raw = chip or None
        if chip.upper() == "INGAAS":
            sensor = "InGaAs"
            sensor_raw = "InGaAs"
        elif chip.upper() == "CMOS":
            sensor = None  # no vendor model on list
            sensor_raw = "CMOS"
        elif chip:
            sensor = chip
        vendor = guess_sensor_vendor(sensor or sensor_raw or "")
        if "INGAAS" in (chip or "").upper():
            vendor = vendor if vendor not in (None, "Unknown") else "Sony"

        color, color_zh = map_color(model, series)
        if sensor == "InGaAs" or color == "SWIR":
            color, color_zh = "SWIR", "SWIR"

        iface = map_interface(cells.get("数据接口"))
        optical = parse_optical(cells.get("芯片尺寸"))
        shutter = map_shutter_from_model(model, series)

        out.append(
            {
                "model": model.strip(),
                "brand": "OPT",
                "series": series,
                "category": "area-scan",
                "product_name": series_raw or model,
                "sensor": sensor,
                "sensor_raw": sensor_raw,
                "chip_vendor_guess": vendor if sensor else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text or (f"{res_w}x{res_h}" if res_w and res_h else None),
                "pixel_um": None,
                "optical_format": optical,
                "shutter": shutter,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": iface,
                "lens_mount": None,
                "url": url,
                "status": "online_list",
                "source": "optmv.com camera list API",
                "scraped_at": today,
                "remark": None,
            }
        )
    return out


def fetch_all(from_cache: bool = False, delay: float = 0.2) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_json = RAW_DIR / "list_all_rows.json"
    if from_cache and cache_json.exists():
        # re-parse from cached page htmls if present
        pages = sorted(RAW_DIR.glob("list_page_*.html"))
        if pages:
            rows: list[dict[str, Any]] = []
            for p in pages:
                rows.extend(parse_list_html(p.read_text(encoding="utf-8", errors="replace")))
            print(f"[cache] pages={len(pages)} rows={len(rows)}", flush=True)
            if rows:
                return rows

    ensure_tdes_js()
    rows: list[dict[str, Any]] = []
    for page in range(1, 40):
        print(f"[list] page {page}", flush=True)
        lst, page_html = post_search(page)
        if not lst or ("OPT-" not in lst and "系列" not in lst):
            print(f"  empty/stop", flush=True)
            break
        (RAW_DIR / f"list_page_{page}.html").write_text(lst, encoding="utf-8", errors="replace")
        part = parse_list_html(lst)
        print(f"  rows={len(part)}", flush=True)
        rows.extend(part)
        if len(part) < 5:
            break
        pages = re.findall(r"\((\d+)\)", page_html or "")
        if pages:
            try:
                maxp = max(int(x) for x in pages if x.isdigit())
                if page >= maxp:
                    break
            except ValueError:
                pass
        if delay:
            time.sleep(delay)
    (RAW_DIR / "list_all_rows.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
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
                for f in ("res_w", "fps", "interface", "optical_format", "color", "sensor")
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
    jpath = CLEAN_DIR / "opt_cameras.json"
    cpath = CLEAN_DIR / "opt_cameras.csv"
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
                "brand": "OPT",
                "count": len(rows),
                "source": "optmv.com xxglq_xjxx_searchlist",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_s = [r for r in rows if r.get("sensor") and r["sensor"] not in {"CMOS"}]
        if with_s:
            write_chips(build_index(with_s), prefix="opt_sensors")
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
    ws.title = "OPT面阵"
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["U"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "OPT 奥普特 — 工业面阵相机（CC1/CH1/CM1，已排除 CL1 线阵）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A6"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A7"] = "数据来源: https://www.optmv.com/product/camera.html (选型列表 API)"
    ws2["A8"] = "说明: 列表「芯片」多为 CMOS/InGaAs，无具体 IMX 型号；传感器型号字段可能为空"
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

    out1 = CLEAN_DIR / "opt_cameras.xlsx"
    out2 = DESKTOP / "OPT_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "OPT_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="OPT area-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--delay", type=float, default=0.2)
    args = ap.parse_args()

    rows = fetch_all(from_cache=args.from_cache, delay=args.delay)
    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} "
        f"res={sum(1 for r in rows if r.get('res_w'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))} "
        f"fps={sum(1 for r in rows if r.get('fps') is not None)} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"sensor={sum(1 for r in rows if r.get('sensor'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
