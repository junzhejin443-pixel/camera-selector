"""
JAI area-scan camera adapter — official Camera Selection Guide.

GET https://www.jai.com/handlers/csg.json
→ products HTML table; filter Type == "Area Scan"

Usage:
  python -m scrapers.brands.jai.adapter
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

from scrapers.lib.normalize import (  # noqa: E402
    normalize_interface,
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.jai.com"
CSG_URL = f"{BASE}/handlers/csg.json"
RAW_DIR = _ROOT / "storage" / "raw" / "jai"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/html;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"{BASE}/products/camera-selection-guide/",
    }
)


def http_get_json(url: str, tries: int = 5) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=60)
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            print(f"  retry {i + 1}/{tries} {type(e).__name__}: {e}", flush=True)
            time.sleep(1.2 + i)
    raise RuntimeError(f"GET JSON failed {url}: {last}")


def series_from_model(model: str, product_line: str | None = None) -> str:
    m = (model or "").strip().upper()
    m2 = re.match(r"([A-Z]+)", m)
    if m2:
        return m2.group(1)
    if product_line:
        # "Go-X Series" → Go-X
        return product_line.replace("Series", "").strip()
    return "JAI"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower()
    if "coaxpress-4" in low or "4-lane" in low or "4-lanes" in low:
        return "CXP4"
    if "coaxpress-2" in low or "2-lane" in low or "2-lanes" in low:
        return "CXP2"
    if "coaxpress-1" in low or "1-lane" in low:
        return "CXP1"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "10 gbps" in low or "10gige" in low or "10 gig" in low:
        return "10GigE"
    if "5 gbps" in low or "5gige" in low or "5 gig" in low:
        return "5GigE"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "usb3" in low or "usb 3" in low:
        return "USB3"
    if "camera link" in low or "pmcl" in low or "cameralink" in low:
        return "CL"
    return normalize_interface(s) or s


def map_color(raw: str | None, spectrum: str | None, model: str) -> tuple[str | None, str | None]:
    spec = (spectrum or "").lower()
    # pure band (not "Visible + NIR" multi-band product notes)
    pure_swir = "swir" in spec and "visible" not in spec
    pure_uv = bool(re.search(r"\buv\b", spec)) and "visible" not in spec
    pure_nir = "nir" in spec and "visible" not in spec and "swir" not in spec

    if pure_swir:
        return "SWIR", "SWIR"
    if pure_uv:
        return "UV", "UV"
    if pure_nir:
        return "NIR", "NIR"
    if "polar" in spec:
        return "Polarization", "偏振"

    if raw:
        s = raw.strip().lower()
        if "mono" in s and "color" in s:
            return "Mono or Color", "彩色/黑白"
        if "mono" in s:
            if pure_nir or re.search(r"\bnir\b", s):
                return "NIR", "NIR"
            if pure_swir or "swir" in s:
                return "SWIR", "SWIR"
            return "Mono", "黑白"
        if "color" in s or "colour" in s or "rgb" in s:
            return "Color", "彩色"
    mu = (model or "").upper()
    if "UV" in mu:
        return "UV", "UV"
    if "SWIR" in mu or mu.startswith("WA"):
        return "SWIR", "SWIR"
    if re.search(r"[-_]C(?:[-_]|$)", mu) or re.search(r"C-(?:PGE|USB|PMCL|CXP|5GE)", mu):
        return "Color", "彩色"
    if re.search(r"[-_]M(?:[-_]|$)", mu) or re.search(r"M-(?:PGE|USB|PMCL|CXP|5GE)", mu):
        return "Mono", "黑白"
    return None, None


def map_sensor(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    if s.upper() in {"N/A", "NA", "-", ""}:
        return None
    s = re.sub(r"^(SONY|Sony)\s+", "", s)
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|PYTHON[\w-]+|CMV[\w-]+|"
        r"AR0[\w-]+|EV76[\w-]+|KAI-?[\w-]+|ICX[\w-]+)",
        s,
        re.I,
    )
    if m:
        return m.group(1)
    return s[:40]


def product_url(model: str, href_quick: str | None) -> str | None:
    slug = (model or "").strip().lower()
    if slug:
        return f"{BASE}/products/{slug}/"
    if href_quick and href_quick.startswith("http"):
        return href_quick
    return None


def parse_csg_html(html: str, scraped_at: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows_out: list[dict[str, Any]] = []
    for tr in soup.find_all("tr")[1:]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) < 14:
            continue
        # [0] tick [1] quick view [2] line [3] model [4] type ...
        product_line = cells[2] or None
        model = cells[3].strip()
        typ = cells[4].strip()
        if not model or model.lower() in {"model", "quick view"}:
            continue
        if typ and typ.lower() != "area scan":
            continue

        color_raw = cells[5]
        spectrum = cells[6]
        mp_raw = cells[7]
        res_raw = cells[8]
        fps_raw = cells[9]
        iface_raw = cells[11]
        sensors_type = cells[12]
        sensor_name = cells[13]
        cell_size = cells[14] if len(cells) > 14 else ""

        res_w = res_h = res_text = None
        if res_raw:
            cleaned = (
                res_raw.replace("px", "")
                .replace("×", "x")
                .replace("*", "x")
                .replace(",", "")
            )
            res_w, res_h, res_text = parse_resolution_hv(cleaned)
            if res_w and res_h:
                if res_h <= 4 and res_w >= 512:
                    continue  # line residual
                if res_w > 30000 or res_h > 30000:
                    res_w = res_h = res_text = None

        mp = None
        if mp_raw and re.search(r"[\d.]+", mp_raw):
            try:
                mp = float(re.search(r"[\d.]+", mp_raw.replace(",", "")).group(0))  # type: ignore
            except Exception:
                mp = None
        if mp is None and res_w and res_h:
            mp = round(res_w * res_h / 1e6, 2)

        sensor = map_sensor(sensor_name)
        color, color_zh = map_color(color_raw, spectrum, model)

        a = tr.find("a")
        qhref = a.get("href") if a else None
        url = product_url(model, qhref)

        rows_out.append(
            {
                "model": model,
                "brand": "JAI",
                "series": series_from_model(model, product_line),
                "product_line": product_line,
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": sensor_name or None,
                "sensor_type": sensors_type or None,
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell_size),
                "optical_format": None,  # not in CSG table
                "shutter": None,  # not in CSG table
                "color": color,
                "color_zh": color_zh,
                "spectrum": spectrum or None,
                "mp": mp,
                "fps": parse_fps(fps_raw),
                "interface": map_interface(iface_raw),
                "lens_mount": None,
                "url": url,
                "docs_url": qhref if qhref and "quick-view" in qhref else None,
                "source": "jai.com/handlers/csg.json",
                "status": "online_csg",
                "scraped_at": scraped_at,
                "remark": "光学尺寸/曝光模式 CSG 表无；可后续详情页补全",
            }
        )
    return rows_out


def fetch_online() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    print(f"[csg] GET {CSG_URL}", flush=True)
    data = http_get_json(CSG_URL)
    (RAW_DIR / "csg.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[csg] amountOfResults={data.get('amountOfResults')}", flush=True)
    html = data.get("products") or ""
    (RAW_DIR / "csg_products.html").write_text(html, encoding="utf-8", errors="ignore")
    rows = parse_csg_html(html, scraped_at)
    print(f"[csg] area-scan rows={len(rows)}", flush=True)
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

    jpath = CLEAN_DIR / "jai_cameras.json"
    cpath = CLEAN_DIR / "jai_cameras.csv"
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
                "brand": "JAI",
                "count": len(rows),
                "source": "csg.json",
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
            write_chips(build_index(with_s), prefix="jai_sensors")
        else:
            print("[chip] no sensor PN", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("product_line", "产品线"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("sensor_type", "传感器类型"),
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "分辨率宽"),
        ("res_h", "分辨率高"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("spectrum", "光谱"),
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
    ws.title = "JAI面阵"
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
    ws.column_dimensions["D"].width = 22

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "JAI — 面阵工业相机（官网 Camera Selection Guide）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有MP: {sum(1 for r in rows if r.get('mp'))}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A7"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A8"] = f"有产品页: {sum(1 for r in rows if r.get('url'))}"
    ws2["A9"] = "数据来源: www.jai.com/handlers/csg.json (Type=Area Scan)"
    ws2["A10"] = "备注: CSG 无光学尺寸/曝光模式/镜头接口"
    ws2["A12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "产品线"
    for i, (k, v) in enumerate(
        Counter(r.get("product_line") for r in rows).most_common(15), 13
    ):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "jai_cameras.xlsx"
    out2 = DESKTOP / "JAI_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "JAI_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="JAI area-scan from CSG JSON").parse_args()
    rows = fetch_online()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "jai_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] product_line", Counter(r.get("product_line") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"mp={sum(1 for r in clean if r.get('mp'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
