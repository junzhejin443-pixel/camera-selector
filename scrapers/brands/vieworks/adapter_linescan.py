"""
Vieworks line-scan + TDI adapter via official Camera Finder.

  POST /en/camera/finder_result
    camera_type=2  → VT / VTS / VTC (Hybrid TDI)
    camera_type=3  → VL (CMOS line scan)

Does NOT overwrite area-scan vieworks_cameras.*.

Usage:
  python -m scrapers.brands.vieworks.adapter_linescan
  python -m scrapers.brands.vieworks.adapter_linescan --from-cache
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

from scrapers.lib.normalize import normalize_interface, parse_pixel_um  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

# reuse helpers from area adapter
from scrapers.brands.vieworks.adapter import (  # noqa: E402
    extract_sensor,
    map_color,
    map_interface,
    map_optical,
    series_from_model,
)

BASE = "https://vision.vieworks.com"
FINDER_URL = f"{BASE}/en/camera/finder_result"
# 2 = TDI (VT*), 3 = line scan (VL*)
FINDER_TYPES = {
    2: {"label": "TDI", "scan_type": "TDI", "category": "TDI线阵"},
    3: {"label": "Line Scan", "scan_type": "line-scan", "category": "线阵"},
}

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


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    """Parse '209㎑' / '120 kHz' / '50㎑' → (kHz, original)."""
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—", "N/A"}:
        return None, s
    # normalize unicode kHz symbol
    s_norm = s.replace("㎑", "kHz").replace("㎒", "MHz").replace("ｋＨｚ", "kHz")
    m = re.search(r"([\d.,]+)\s*(k\s*hz|khz|mhz|hz)?", s_norm, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "mhz":
        val = val * 1000.0
    elif unit == "hz" and val >= 1000:
        val = val / 1000.0
    return val, s


def parse_h_resolution(raw: str | None) -> tuple[int | None, str | None]:
    """
    Line finder uses '8k' / '16k' / '18k' / '23k' (not WxH).
    Store res_w ≈ N*1000, res_text original.
    """
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—"}:
        return None, s
    # 16384 / 8192 style
    m_num = re.search(r"^(\d{3,6})$", s.replace(",", ""))
    if m_num:
        return int(m_num.group(1)), s
    # 16k / 8K / 23k
    m_k = re.search(r"([\d.]+)\s*[kK]", s)
    if m_k:
        try:
            n = float(m_k.group(1))
            # industry convention: 8k→8192 if integer 8, else N*1000
            if n in {2, 4, 8, 16}:
                return int(n * 1024), s
            return int(round(n * 1000)), s
        except ValueError:
            pass
    # WxH rare
    m_wh = re.search(r"(\d+)\s*[x×*]\s*(\d+)", s, re.I)
    if m_wh:
        return int(m_wh.group(1)), s
    return None, s


def series_from_line_model(model: str) -> str:
    m = (model or "").strip().upper()
    if m.startswith("VTS"):
        return "VTS"
    if m.startswith("VTC"):
        return "VTC"
    if m.startswith("VT"):
        return "VT"
    if m.startswith("VL"):
        return "VL"
    return series_from_model(model)


def parse_finder_html(
    html: str,
    scraped_at: str,
    *,
    camera_type: int,
    meta: dict[str, str],
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, Any]] = []
    for row in soup.select(".tbody .row"):
        cells = row.select(":scope > .cell")
        if len(cells) < 5:
            cells = row.select(".cell")
        texts = [c.get_text(" ", strip=True) for c in cells]
        a = row.select_one("a")
        model = a.get_text(" ", strip=True) if a else (texts[0] if texts else "")
        model = re.sub(r"\s+", " ", model).strip()
        if not model or model.lower() in {"model name", "model"}:
            continue

        def cell_class(*classes: str) -> str | None:
            for cls in classes:
                el = row.select_one(f".cell.{cls}")
                if el:
                    return el.get_text(" ", strip=True)
            return None

        # line table: model, res, line rate, iface, sensor type(=color), pixel, sensor model
        res_cell = cell_class("w2") or (texts[1] if len(texts) > 1 else None)
        rate_cell = cell_class("w3") or (texts[2] if len(texts) > 2 else None)
        iface_cell = cell_class("w4") or (texts[3] if len(texts) > 3 else None)
        # header says Sensor Type but values are Monochrome/Color
        color_cell = cell_class("w5") or (texts[4] if len(texts) > 4 else None)
        pixel_cell = cell_class("w6") or (texts[5] if len(texts) > 5 else None)
        sensor_cell = cell_class("w8", "w7", "w9") or (texts[6] if len(texts) > 6 else None)

        res_w, res_text = parse_h_resolution(res_cell)
        line_rate_khz, line_rate_text = parse_line_rate(rate_cell)
        sensor = extract_sensor(sensor_cell)
        if sensor and sensor.upper() in {"VIEWORKS", "N/A", "-"}:
            # hybrid TDI own sensor — keep brand label only if no PN
            sensor = "Vieworks Hybrid TDI" if "vieworks" in (sensor_cell or "").lower() else None
        color, color_zh = map_color(color_cell, model)
        href = a["href"] if a and a.has_attr("href") else None
        if href and href.startswith("/"):
            href = BASE + href

        # refine series / category from model prefix
        series = series_from_line_model(model)
        scan_type = meta["scan_type"]
        category = meta["category"]
        if series in {"VT", "VTS", "VTC"}:
            scan_type, category = "TDI", "TDI线阵"
        elif series == "VL":
            scan_type, category = "line-scan", "线阵"

        pixel = parse_pixel_um(pixel_cell)
        if pixel is None and pixel_cell:
            # 3.5µm with unicode mu
            m = re.search(r"([\d.]+)\s*[uμµ]?m", pixel_cell.replace("µ", "u").replace("μ", "u"), re.I)
            if m:
                try:
                    pixel = float(m.group(1))
                except ValueError:
                    pass

        rows.append(
            {
                "model": model,
                "brand": "Vieworks",
                "brand_en": "Vieworks",
                "series": series,
                "category": category,
                "scan_type": scan_type,
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": (sensor_cell or None) if sensor_cell not in {None, "-", "N/A"} else None,
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else (
                    "Vieworks" if series in {"VT", "VTS", "VTC"} else None
                ),
                "res_w": res_w,
                "res_h": None,  # TDI stages not in finder
                "res_text": res_text or (str(res_cell).strip() if res_cell else None),
                "pixel_um": pixel,
                "optical_format": None,
                "shutter": None,
                "color": color,
                "color_zh": color_zh,
                "mp": None,
                "fps": None,
                "line_rate_khz": line_rate_khz,
                "line_rate_text": line_rate_text,
                "interface": map_interface(iface_cell),
                "lens_mount": None,
                "url": href,
                "docs_url": href if href and "download.vieworks" in (href or "") else None,
                "source": f"vision.vieworks.com/camera/finder_result camera_type={camera_type}",
                "status": "online_finder",
                "scraped_at": scraped_at,
                "remark": meta["label"],
                "finder_type": camera_type,
            }
        )
    return rows


def fetch_finder(camera_type: int) -> list[dict[str, Any]]:
    meta = FINDER_TYPES[camera_type]
    scraped_at = date.today().isoformat()
    print(f"[finder] POST camera_type={camera_type} ({meta['label']})", flush=True)
    r = http_post(
        FINDER_URL,
        {
            "camera_type": camera_type,
            "res_min": 0,
            "res_max": 1500,
            "fr_min": 0,
            "fr_max": 1500,
        },
    )
    label = "tdi" if camera_type == 2 else "line"
    (RAW_DIR / f"finder_{label}.html").write_text(r.text, encoding="utf-8", errors="ignore")
    rows = parse_finder_html(r.text, scraped_at, camera_type=camera_type, meta=meta)
    print(f"[finder] type={camera_type} parsed {len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for ct, fname in [(2, "finder_tdi.html"), (3, "finder_line.html")]:
        path = RAW_DIR / fname
        if not path.exists():
            # legacy name from probe
            alt = RAW_DIR / ("finder_line.html" if ct == 2 else "finder_tdi.html")
            # prefer correct mapping: type2→tdi, type3→line
            if ct == 2 and (RAW_DIR / "finder_line.html").exists() and not path.exists():
                # probe saved type2 as finder_line — detect by content
                pass
            print(f"[cache] missing {path}", flush=True)
            continue
        meta = FINDER_TYPES[ct]
        html = path.read_text(encoding="utf-8", errors="ignore")
        part = parse_finder_html(html, scraped_at, camera_type=ct, meta=meta)
        print(f"[cache] {fname} → {len(part)}", flush=True)
        rows.extend(part)
    # if empty, try probe filenames swapped
    if not rows:
        for fname, ct in [("finder_line.html", 2), ("finder_tdi.html", 3)]:
            path = RAW_DIR / fname
            if not path.exists():
                continue
            meta = FINDER_TYPES[ct]
            # sniff series to assign type
            html = path.read_text(encoding="utf-8", errors="ignore")
            if "VTS-" in html or "VT-" in html:
                ct, meta = 2, FINDER_TYPES[2]
            elif "VL-" in html:
                ct, meta = 3, FINDER_TYPES[3]
            part = parse_finder_html(html, scraped_at, camera_type=ct, meta=meta)
            rows.extend(part)
            print(f"[cache-sniff] {fname} type={ct} n={len(part)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", " ", (r.get("model") or "")).strip().upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in (
                    "res_w",
                    "line_rate_khz",
                    "interface",
                    "pixel_um",
                    "color",
                    "sensor",
                )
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
    return sorted(
        best.values(),
        key=lambda x: (x.get("scan_type") or "", x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "vieworks_linescan_cameras.json"
    cpath = CLEAN_DIR / "vieworks_linescan_cameras.csv"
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

    (RAW_DIR / "linescan_import_meta.json").write_text(
        json.dumps(
            {
                "brand": "Vieworks",
                "category": "line-scan+TDI",
                "count": len(rows),
                "source": "finder_result camera_type=2(TDI)+3(Line)",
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
            if r.get("sensor") and "Hybrid TDI" not in str(r.get("sensor"))
        ]
        if with_s:
            write_chips(build_index(with_s), prefix="vieworks_linescan_sensors")
        else:
            print("[chip] few/no external sensor PN — skip or sparse", flush=True)
            if with_s:
                pass
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "水平分辨率"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("interface", "接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Vieworks线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")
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
    ws.column_dimensions["A"].width = 26

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Vieworks — 线阵 VL + Hybrid TDI (VT/VTS/VTC)"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A9"] = "数据来源: vision.vieworks.com finder_result camera_type=2(TDI)+3(Line)"
    ws2["A10"] = "分辨率多为 8k/16k/18k/23k 营销标称；res_w 为换算近似值"
    ws2["A12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "扫描类型"
    for i, (k, v) in enumerate(Counter(r.get("scan_type") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J12"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 13):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "vieworks_linescan_cameras.xlsx"
    out2 = DESKTOP / "Vieworks_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Vieworks_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Vieworks line-scan + TDI Camera Finder")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--tdi-only", action="store_true")
    ap.add_argument("--line-only", action="store_true")
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    if args.from_cache:
        rows = load_from_cache()
    else:
        types = []
        if args.tdi_only:
            types = [2]
        elif args.line_only:
            types = [3]
        else:
            types = [2, 3]
        rows = []
        for ct in types:
            rows.extend(fetch_finder(ct))
            time.sleep(0.4)

    write_outputs(rows)
    clean = json.loads(
        (CLEAN_DIR / "vieworks_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] scan_type", Counter(r.get("scan_type") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} res={s.get('res_text')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')} type={s.get('scan_type')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
