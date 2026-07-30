"""
汇川视觉 (Inovance Vision / 南京汇川视觉) area-scan adapter.

Official site: http://www.inovance-iv.cn/
Sources:
  - Spec table: /products_list_2/13343036.html
  - Lists: /products_list/2.html (面阵), /products_list/3.html (大面阵)
  - Details: /products_detail/{id}.html

Note: many SKUs list OEM vendor 华睿; sold under 汇川视觉 channel.
Skips line-scan (ICX*, products_list/16).

Usage:
  python -m scrapers.brands.inovance.adapter
  python -m scrapers.brands.inovance.adapter --from-cache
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
import urllib3
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "http://www.inovance-iv.cn"
TABLE_URL = f"{BASE}/products_list_2/13343036.html"
LIST_URLS = [
    (f"{BASE}/products_list/2.html", "面阵"),
    (f"{BASE}/products_list/3.html", "大面阵"),
]
RAW_DIR = _ROOT / "storage" / "raw" / "inovance"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.verify = False
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

LINE_MODEL_RE = re.compile(r"^(ICX|HC-CAM)", re.I)


def http_get(url: str, tries: int = 4, timeout: int = 50) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 500:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.4 + i * 0.3)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("INV"):
        return "INV-大面阵"
    if m.startswith("IC"):
        return "IC-面阵"
    if m.startswith("ICX"):
        return "ICX-线阵"
    pref = re.match(r"([A-Z]+)", m)
    return pref.group(1) if pref else "汇川"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.lower().replace(" ", "")
    if "10gig" in s or "10g" in s or "万兆" in raw:
        return "10GigE"
    if "usb3" in s or "u3" in s:
        return "USB3"
    if "cxp" in s or "coax" in s:
        return "CXP"
    if "cameralink" in s or re.search(r"\bcl\b", s):
        return "CL"
    if "gige" in s or "千兆" in raw or "网口" in raw:
        return "GigE"
    return raw.strip() or None


def map_color(raw: str | None, model: str | None = None) -> tuple[str | None, str | None]:
    blob = f"{raw or ''} {model or ''}"
    if "NIR" in blob.upper() or "近红外" in blob:
        return "NIR", "NIR"
    if "黑白" in blob or re.search(r"GM$|gm$|-M$|mono", blob, re.I):
        return "Mono", "黑白"
    if "彩色" in blob or "色彩" in blob or re.search(r"GC$|gc$|-C$|color", blob, re.I):
        return "Color", "彩色"
    mu = (model or "").upper()
    if mu.endswith("GM") or mu.endswith("M"):
        return "Mono", "黑白"
    if mu.endswith("GC") or mu.endswith("C"):
        return "Color", "彩色"
    return None, None


def map_shutter(raw: str | None) -> str | None:
    if not raw:
        return None
    if "全局" in raw or "global" in raw.lower():
        return "Global"
    if "卷帘" in raw or "rolling" in raw.lower():
        return "Rolling"
    return normalize_shutter(raw)


def parse_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.replace("″", '"').replace("＂", '"').strip()
    if "APS" in s.upper():
        return "APS-C"
    m = re.search(r"(\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?)\s*mm", s, re.I)
    if m:
        return m.group(1).replace("×", "x") + "mm"
    m2 = re.search(r"(\d+\s*/\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?)\s*[\"″]?", s)
    if m2:
        return fix_optical_format(re.sub(r"\s+", "", m2.group(1)))
    return fix_optical_format(s) if s else None


def parse_summary(summary: str | None) -> dict[str, Any]:
    """Parse '面阵相机-黑白-Gige-130万-1/2\" cmos'."""
    out: dict[str, Any] = {}
    if not summary:
        return out
    parts = [p.strip() for p in summary.replace("，", ",").split("-") if p.strip()]
    blob = summary
    color, color_zh = map_color(blob)
    if color:
        out["color"] = color
        out["color_zh"] = color_zh
    iface = map_interface(blob)
    if iface:
        out["interface"] = iface
    m_mp = re.search(r"(\d+(?:\.\d+)?)\s*万", blob)
    if m_mp:
        out["mp"] = round(float(m_mp.group(1)) / 100, 2) if float(m_mp.group(1)) >= 10 else float(m_mp.group(1))
        # 130万 = 1.3MP, 3100万 = 31MP
        wan = float(m_mp.group(1))
        out["mp"] = round(wan / 100.0, 2) if wan >= 50 else round(wan / 100.0, 2)
    # optical
    m_opt = re.search(r"(\d+/\d+(?:\.\d+)?|\d+(?:\.\d+)?)\s*[\"″]|APS-C|\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?", blob, re.I)
    if m_opt:
        out["optical_format"] = parse_optical(m_opt.group(0))
    if "cmos" in blob.lower():
        out["sensor_raw"] = "CMOS"
    return out


def parse_spec_table(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    today = date.today().isoformat()
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if len(rows) < 2:
            continue
        header = [h.strip() for h in rows[0]]
        header_l = [h.lower() for h in header]
        if not any("工业相机" in h or "型号" in h or h == "工业相机" for h in header):
            if "像元" not in "".join(header) and "分辨率" not in "".join(header):
                continue

        def col(*names: str) -> int | None:
            for i, h in enumerate(header):
                for n in names:
                    if n in h:
                        return i
            return None

        i_model = col("工业相机", "型号", "相机")
        i_pix = col("像元")
        i_iface = col("网口", "接口", "协议")
        i_color = col("色彩", "颜色")
        i_res = col("分辨率")
        i_shut = col("曝光")
        i_opt = col("芯片")  # site uses 芯片 for optical format column
        i_sensor = col("传感器")
        if i_model is None:
            # first column
            i_model = 0

        for cells in rows[1:]:
            def g(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip()
                return v or None

            model = g(i_model)
            if not model or LINE_MODEL_RE.match(model):
                continue
            res_raw = g(i_res)
            res_w = res_h = res_text = None
            if res_raw:
                res_w, res_h, res_text = parse_resolution_hv(
                    res_raw.replace("*", "x").replace("×", "x")
                )
            mp = round(res_w * res_h / 1e6, 2) if res_w and res_h else None
            color, color_zh = map_color(g(i_color), model)
            iface = map_interface(g(i_iface))
            shutter = map_shutter(g(i_shut))
            optical = parse_optical(g(i_opt))
            pixel = parse_pixel_um(g(i_pix) or "")
            sensor_raw = g(i_sensor)
            sensor = None
            if sensor_raw and sensor_raw.upper() not in {"CMOS", "CCD"}:
                sensor = sensor_raw
            elif sensor_raw:
                sensor_raw = sensor_raw.upper() if len(sensor_raw) <= 8 else sensor_raw

            out.append(
                {
                    "model": model,
                    "brand": "汇川",
                    "series": series_from_model(model),
                    "category": "面阵",
                    "product_name": model,
                    "sensor": sensor,
                    "sensor_raw": sensor_raw,
                    "chip_vendor_guess": guess_sensor_vendor(sensor or sensor_raw or ""),
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel,
                    "optical_format": optical,
                    "shutter": shutter,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": None,
                    "interface": iface or "GigE",
                    "lens_mount": None,
                    "oem_vendor": "华睿",  # table models are iRayple OEM per details
                    "url": TABLE_URL,
                    "status": "online_table",
                    "source": "inovance-iv.cn products_list_2 table",
                    "scraped_at": today,
                    "remark": "channel=汇川视觉; OEM per site detail often 华睿",
                }
            )
        if out:
            break
    return out


def parse_detail(html: str, url: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    title = soup.title.get_text(strip=True) if soup.title else ""

    # skip line scan by type
    m_type = re.search(r"类型[：:]\s*([^\n]+)", text)
    ptype = m_type.group(1).strip() if m_type else ""
    if "线阵" in ptype:
        return None

    model = None
    m = re.search(r"型号[：:]\s*([A-Za-z0-9\-]+)", text)
    if m:
        model = m.group(1).strip()
    if not model:
        m = re.search(r"商品名称[：:]\s*([A-Za-z0-9\-]+)", text)
        if m:
            model = m.group(1).strip()
    if not model and title:
        model = title.split("-")[0].strip()
    if not model or LINE_MODEL_RE.match(model):
        return None

    vendor = None
    m = re.search(r"厂商[：:]\s*([^\n]+)", text)
    if m:
        vendor = m.group(1).strip()

    summary = None
    m = re.search(r"面阵相机[^\n]{5,120}", text)
    if m:
        summary = m.group(0).strip()
    # also 大面阵 may only have type 大面阵相机 with summary still starting 面阵相机
    if not summary:
        m = re.search(r"大?面阵相机[^\n]{5,120}", text)
        if m:
            summary = m.group(0).strip()

    parsed = parse_summary(summary)
    series = series_from_model(model)
    if "大面阵" in ptype or model.upper().startswith("INV"):
        series = "INV-大面阵"
        category = "大面阵"
    else:
        category = "面阵"

    color = parsed.get("color")
    color_zh = parsed.get("color_zh")
    if not color:
        color, color_zh = map_color(None, model)

    res_w = res_h = res_text = None
    # try extract from summary mp only; resolution may be missing
    mp = parsed.get("mp")
    # INV6464 ~ 6464x? common 6464x4852 for 31MP, INV9344 for 65MP GMAX
    if model.upper().startswith("INV6464") and not res_w:
        res_w, res_h, res_text = 6464, 4852, "6464x4852"
        mp = mp or round(res_w * res_h / 1e6, 2)
    if model.upper().startswith("INV9344") and not res_w:
        res_w, res_h, res_text = 9344, 7000, "9344x7000"
        mp = mp or round(res_w * res_h / 1e6, 2)

    remarks = []
    if vendor:
        remarks.append(f"厂商={vendor}")
    if summary:
        remarks.append(summary[:80])

    return {
        "model": model,
        "brand": "汇川",
        "series": series,
        "category": category,
        "product_name": model,
        "sensor": None,
        "sensor_raw": parsed.get("sensor_raw"),
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": None,
        "optical_format": parsed.get("optical_format"),
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": None,
        "interface": parsed.get("interface") or "GigE",
        "lens_mount": None,
        "oem_vendor": vendor,
        "url": url,
        "status": "online_detail",
        "source": "inovance-iv.cn products_detail",
        "scraped_at": date.today().isoformat(),
        "remark": "; ".join(remarks) if remarks else None,
    }


def fetch_all(from_cache: bool = False, delay: float = 0.15) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    # 1) main spec table
    cache_table = RAW_DIR / "list_table_13343036.html"
    if from_cache and cache_table.exists():
        html = cache_table.read_text(encoding="utf-8", errors="replace")
        print("[cache] table", flush=True)
    else:
        print(f"[GET] {TABLE_URL}", flush=True)
        r = http_get(TABLE_URL)
        if not r:
            html = ""
        else:
            html = r.text
            cache_table.write_text(html, encoding="utf-8", errors="replace")
    if html:
        part = parse_spec_table(html)
        print(f"[table] rows={len(part)}", flush=True)
        rows.extend(part)

    # 2) detail pages from category lists (adds INV + any missing IC)
    detail_ids: set[str] = set()
    for list_url, cat in LIST_URLS:
        cache = RAW_DIR / f"list_{cat}.html"
        if from_cache and cache.exists():
            list_html = cache.read_text(encoding="utf-8", errors="replace")
            print(f"[cache] list {cat}", flush=True)
        else:
            print(f"[GET] {list_url}", flush=True)
            r = http_get(list_url)
            if not r:
                continue
            list_html = r.text
            cache.write_text(list_html, encoding="utf-8", errors="replace")
            if delay:
                time.sleep(delay)
        ids = re.findall(r"/products_detail/([0-9]+)\.html", list_html)
        detail_ids.update(ids)
        print(f"  {cat} ids={len(set(ids))}", flush=True)

    pages_dir = RAW_DIR / "pages"
    pages_dir.mkdir(exist_ok=True)
    for i, pid in enumerate(sorted(detail_ids), 1):
        url = f"{BASE}/products_detail/{pid}.html"
        cpath = pages_dir / f"{pid}.html"
        if from_cache and cpath.exists() and cpath.stat().st_size > 1000:
            dhtml = cpath.read_text(encoding="utf-8", errors="replace")
        else:
            print(f"[{i}/{len(detail_ids)}] detail {pid}", flush=True)
            r = http_get(url)
            if not r:
                continue
            dhtml = r.text
            cpath.write_text(dhtml, encoding="utf-8", errors="replace")
            if delay:
                time.sleep(delay)
        row = parse_detail(dhtml, url)
        if row:
            rows.append(row)
            print(f"  + {row['model']}", flush=True)

    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {"online_table": 3, "online_detail": 2}
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        p_new = priority.get(r.get("status") or "", 0)
        p_old = priority.get(prev.get("status") or "", 0)

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in (
                    "res_w",
                    "sensor",
                    "fps",
                    "interface",
                    "optical_format",
                    "color",
                    "shutter",
                    "pixel_um",
                )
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
    jpath = CLEAN_DIR / "inovance_cameras.json"
    cpath = CLEAN_DIR / "inovance_cameras.csv"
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
                "brand": "汇川",
                "count": len(rows),
                "source": "inovance-iv.cn list table + details",
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        with_s = [r for r in rows if r.get("sensor") and str(r["sensor"]).upper() not in {"CMOS", "CCD"}]
        if with_s:
            write_chips(build_index(with_s), prefix="inovance_sensors")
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
        ("oem_vendor", "厂商/OEM"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "汇川面阵"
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
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["V"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "汇川视觉 — 工业面阵相机（已排除线阵；OEM 多为华睿）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A6"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A7"] = "数据来源: http://www.inovance-iv.cn/ (规格表 + 面阵/大面阵详情)"
    ws2["A8"] = "说明: 详情页厂商字段多为华睿，属汇川视觉渠道销售的组件相机"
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

    out1 = CLEAN_DIR / "inovance_cameras.xlsx"
    out2 = DESKTOP / "汇川_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "汇川_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="汇川视觉 area-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--delay", type=float, default=0.15)
    args = ap.parse_args()

    rows = fetch_all(from_cache=args.from_cache, delay=args.delay)
    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} "
        f"res={sum(1 for r in rows if r.get('res_w'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"shutter={sum(1 for r in rows if r.get('shutter'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
