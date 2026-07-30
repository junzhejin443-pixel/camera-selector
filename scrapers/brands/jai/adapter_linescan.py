"""
JAI line-scan adapter — official Camera Selection Guide.

GET https://www.jai.com/handlers/csg.json
→ products HTML table; filter Type == "Line Scan"

Product lines: Sweep / Sweep+ / Wave

Does NOT overwrite area-scan jai_cameras.*.

Usage:
  python -m scrapers.brands.jai.adapter_linescan
  python -m scrapers.brands.jai.adapter_linescan --from-cache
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

from scrapers.lib.normalize import parse_pixel_um  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.jai.adapter import (  # noqa: E402
    map_color,
    map_interface,
    map_sensor,
    product_url,
    series_from_model,
)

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


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s.upper() in {"N/A", "-", "—"}:
        return None, s
    m = re.search(r"([\d.,]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "hz" and val >= 1000:
        val = val / 1000.0
    return val, s


def parse_h_resolution(raw: str | None) -> tuple[int | None, int | None, str | None]:
    """
    CSG line scan uses '16K' / '8K' / '2K' or rarely WxH.
    """
    if not raw:
        return None, None, None
    s = str(raw).strip()
    if not s or s.upper() in {"N/A", "-"}:
        return None, None, s
    # WxH
    m_wh = re.search(r"(\d+)\s*[x×*]\s*(\d+)", s.replace(",", ""), re.I)
    if m_wh:
        return int(m_wh.group(1)), int(m_wh.group(2)), s
    # 16K / 8k
    m_k = re.search(r"([\d.]+)\s*[kK]", s)
    if m_k:
        n = float(m_k.group(1))
        if n in {2, 4, 8, 16}:
            return int(n * 1024), 1, s
        return int(round(n * 1000)), 1, s
    m_num = re.search(r"^(\d{3,6})$", s.replace(",", ""))
    if m_num:
        return int(m_num.group(1)), 1, s
    return None, None, s


def product_line_series(product_line: str | None, model: str) -> str:
    pl = (product_line or "").strip()
    if pl:
        # Sweep+ Series → Sweep+
        return re.sub(r"\s*Series\s*$", "", pl, flags=re.I).strip() or pl
    m = (model or "").upper()
    if m.startswith("SW"):
        if "TL" in m or re.search(r"T[-_]", m):
            return "Sweep+"
        return "Sweep"
    if m.startswith("WA") or m.startswith("WAVE"):
        return "Wave"
    return series_from_model(model, product_line)


def category_from_res(res_w: int | None, res_text: str | None, model: str) -> str:
    blob = f"{res_text or ''} {model or ''}".upper()
    if re.search(r"16K|16384", blob) or (res_w and res_w >= 12000):
        return "16K"
    if re.search(r"8K|8192", blob) or (res_w and res_w >= 6000):
        return "8K"
    if re.search(r"4K|4096", blob) or (res_w and res_w >= 3000):
        return "4K"
    if re.search(r"2K|2048", blob) or (res_w and res_w >= 1000):
        return "2K"
    return "线阵"


def parse_csg_line_html(html: str, scraped_at: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows_out: list[dict[str, Any]] = []
    for tr in soup.find_all("tr")[1:]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) < 14:
            continue
        product_line = cells[2] or None
        model = cells[3].strip()
        typ = cells[4].strip()
        if not model or model.lower() in {"model", "quick view"}:
            continue
        if not typ or typ.lower() != "line scan":
            continue

        color_raw = cells[5]
        spectrum = cells[6]
        # cells[7] MP usually N/A for line
        res_raw = cells[8]
        rate_raw = cells[9]
        # cells[10] ROI
        iface_raw = cells[11]
        sensors_type = cells[12]
        sensor_name = cells[13]
        cell_size = cells[14] if len(cells) > 14 else ""

        res_w, res_h, res_text = parse_h_resolution(res_raw)
        line_rate_khz, line_rate_text = parse_line_rate(rate_raw)
        sensor = map_sensor(sensor_name)
        color, color_zh = map_color(color_raw, spectrum, model)
        series = product_line_series(product_line, model)
        cat = category_from_res(res_w, res_text, model)

        # Sweep+ often trilinear / prism color line
        scan_type = "line-scan"
        if "Sweep+" in series or "SWEEP+" in series.upper() or re.search(
            r"TL|TRILINEAR|PRISM", model, re.I
        ):
            if color == "Color" or "TL" in model.upper():
                scan_type = "trilinear"  # multi-line color
        if spectrum and "swir" in spectrum.lower():
            scan_type = "SWIR-line"
            if color in (None, "Mono"):
                color, color_zh = "SWIR", "SWIR"

        a = tr.find("a")
        qhref = a.get("href") if a else None
        url = product_url(model, qhref)

        pixel = parse_pixel_um(cell_size)
        if pixel is None and cell_size:
            m = re.search(
                r"([\d.]+)\s*(?:μm|um|µm)?\s*[x×*]",
                cell_size.replace("µ", "u").replace("μ", "u"),
                re.I,
            )
            if m:
                try:
                    pixel = float(m.group(1))
                except ValueError:
                    pass

        rows_out.append(
            {
                "model": model,
                "brand": "JAI",
                "brand_en": "JAI",
                "series": series,
                "product_line": product_line,
                "category": cat,
                "scan_type": scan_type,
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": sensor_name or None,
                "sensor_type": sensors_type or None,
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                "res_w": res_w,
                "res_h": res_h if res_h is not None else 1,
                "res_text": res_text or res_raw,
                "pixel_um": pixel,
                "optical_format": None,
                "shutter": None,
                "color": color,
                "color_zh": color_zh,
                "spectrum": spectrum or None,
                "mp": None,
                "fps": None,
                "line_rate_khz": line_rate_khz,
                "line_rate_text": line_rate_text,
                "interface": map_interface(iface_raw),
                "lens_mount": None,
                "url": url,
                "docs_url": qhref if qhref and "quick-view" in (qhref or "") else None,
                "source": "jai.com/handlers/csg.json (Type=Line Scan)",
                "status": "online_csg",
                "scraped_at": scraped_at,
                "remark": None,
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
    html = data.get("products") or ""
    (RAW_DIR / "csg_products.html").write_text(html, encoding="utf-8", errors="ignore")
    rows = parse_csg_line_html(html, scraped_at)
    print(f"[csg] line-scan rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    html_path = RAW_DIR / "csg_products.html"
    if html_path.exists():
        html = html_path.read_text(encoding="utf-8", errors="ignore")
    else:
        jpath = RAW_DIR / "csg.json"
        data = json.loads(jpath.read_text(encoding="utf-8"))
        html = data.get("products") or ""
    rows = parse_csg_line_html(html, scraped_at)
    print(f"[cache] line-scan rows={len(rows)}", flush=True)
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
    out.sort(
        key=lambda x: (
            x.get("product_line") or "",
            x.get("category") or "",
            x.get("model") or "",
        )
    )
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "jai_linescan_cameras.json"
    cpath = CLEAN_DIR / "jai_linescan_cameras.csv"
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
                "brand": "JAI",
                "category": "line-scan",
                "count": len(rows),
                "source": "csg.json Type=Line Scan",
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
            write_chips(build_index(with_s), prefix="jai_linescan_sensors")
        else:
            print("[chip] no sensor PN — skip", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("product_line", "产品线"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("sensor_type", "传感器类型"),
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("spectrum", "光谱"),
        ("interface", "接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "JAI线阵"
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
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["D"].width = 16

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "JAI — 线阵 Sweep / Sweep+ / Wave（Camera Selection Guide）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A9"] = "数据来源: jai.com/handlers/csg.json (Type=Line Scan)"
    ws2["A10"] = "分辨率多为 2K/4K/8K/16K 标称；res_w 为换算值"
    ws2["A12"] = "产品线"
    for i, (k, v) in enumerate(Counter(r.get("product_line") for r in rows).most_common(), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "分类"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J12"] = "颜色"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 13):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "jai_linescan_cameras.xlsx"
    out2 = DESKTOP / "JAI_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "JAI_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="JAI line-scan from Camera Selection Guide")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = fetch_online()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "jai_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] product_line", Counter(r.get("product_line") for r in clean).most_common())
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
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
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')} line={s.get('product_line')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
