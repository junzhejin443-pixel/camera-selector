"""
Chromasens (Allied Vision) line-scan camera adapter.

Chromasens line-scan portfolio is hosted on alliedvision.com.
User may write CHROMASENSE / Chromasens.

API:
  GET /en/products/line-scan-cameras/<family>/cameradata
  → { cameras: [ { model, resolutionH, resolutionV, lineRateSearch, interface, ... } ] }

Usage:
  python -m scrapers.brands.chromasens.adapter_linescan
  python -m scrapers.brands.chromasens.adapter_linescan --from-cache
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

BASE = "https://www.alliedvision.com"
# Family-level cameradata (aggregates sub-series when available)
FAMILIES = [
    ("allPIXA neo", f"{BASE}/en/products/line-scan-cameras/allpixa-neo/cameradata"),
    ("allPIXA evo", f"{BASE}/en/products/line-scan-cameras/evo/cameradata"),
    ("allPIXA pro", f"{BASE}/en/products/line-scan-cameras/allpixa-pro/cameradata"),
    ("allPIXA wave", f"{BASE}/en/products/line-scan-cameras/allpixa-wave/cameradata"),
    ("allPIXA SWIR", f"{BASE}/en/products/line-scan-cameras/allpixa-swir/cameradata"),
    ("chromaPIXA", f"{BASE}/en/products/line-scan-cameras/chromapixa/cameradata"),
    ("3DPIXA", f"{BASE}/en/products/line-scan-cameras/3dpixa/cameradata"),
]

RAW_DIR = _ROOT / "storage" / "raw" / "chromasens"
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
        "Accept-Language": "en-US,en;q=0.9",
        "X-Requested-With": "XMLHttpRequest",
    }
)


def http_get_json(url: str, tries: int = 4) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50)
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    raise RuntimeError(f"GET JSON failed {url}: {last}")


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).lower().replace(" ", "").replace("_", "")
    if "coaxpress" in s or s in {"cxp", "cxp12"}:
        return "CXP"
    if "10gige" in s or "10g" in s:
        return "10GigE"
    if "gige" in s:
        return "GigE"
    if "cameralink" in s or s in {"cl", "cameralink"}:
        return "CL"
    if "usb3" in s:
        return "USB3"
    return str(raw)[:40]


def map_color(chroma: str | None, spectrum: list | None, model: str = "") -> tuple[str, str]:
    blob = f"{chroma or ''} {model} {' '.join(spectrum or [])}".lower()
    if "swir" in blob:
        return "SWIR", "SWIR"
    if "nir" in blob and ("color" in blob or "rgb" in blob):
        return "Color+NIR", "彩色+NIR"
    if "nir" in blob and "mono" in blob:
        return "Mono+NIR", "黑白+NIR"
    if "color" in blob or "rgb" in blob:
        return "Color", "彩色"
    if "mono" in blob:
        return "Mono", "黑白"
    return "Mono", "黑白"


def parse_pixel(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", "."))
    except ValueError:
        m = re.search(r"([\d.]+)", str(raw))
        return float(m.group(1)) if m else None


def series_from_model(model: str, family: str) -> str:
    m = (model or "").lower()
    # 3DPIXA first (names often include evo/pro/wave)
    if "3dpixa" in m or "3d pixa" in m:
        return "3DPIXA"
    if "chroma" in m:
        return "chromaPIXA"
    if "swir" in m:
        return "allPIXA SWIR"
    if "neo" in m:
        return "allPIXA neo"
    if "wave" in m:
        return "allPIXA wave"
    if "evo" in m:
        return "allPIXA evo"
    if "pro" in m:
        return "allPIXA pro"
    return family or "Chromasens"


def scan_type_from(series: str, model: str) -> str:
    blob = f"{series} {model}".lower()
    if "3d" in blob:
        return "3D-line"
    if "swir" in blob:
        return "SWIR-line"
    if "chroma" in blob:
        return "color-measure-line"
    return "line-scan"


def map_camera(c: dict[str, Any], *, family_hint: str, scraped_at: str, source: str) -> dict[str, Any] | None:
    model = (c.get("model") or "").strip()
    if not model:
        return None
    family = c.get("productFamilyName") or family_hint or "Chromasens"
    series = series_from_model(model, family)
    product_series = c.get("productSeriesName") or series
    res_w = c.get("resolutionH")
    res_h = c.get("resolutionV")
    try:
        res_w = int(res_w) if res_w is not None else None
    except (TypeError, ValueError):
        res_w = None
    try:
        res_h = int(res_h) if res_h is not None else None
    except (TypeError, ValueError):
        res_h = None

    line_rate = c.get("lineRateSearch")
    try:
        line_rate_khz = float(line_rate) if line_rate is not None else None
    except (TypeError, ValueError):
        line_rate_khz = None

    iface = map_interface(c.get("interface"))
    pixel = parse_pixel(c.get("pixelSize"))
    spectrum = c.get("spectrum") if isinstance(c.get("spectrum"), list) else []
    color, color_zh = map_color(c.get("chroma"), spectrum, model)
    scan_type = scan_type_from(series, model)

    link = c.get("productSeriesPageLink") or ""
    if link and not link.startswith("http"):
        link = urljoin(BASE + "/", link.lstrip("/"))

    category = "线阵"
    if scan_type == "3D-line":
        category = "3D线阵"
    elif scan_type == "SWIR-line":
        category = "SWIR线阵"
    elif scan_type == "color-measure-line":
        category = "测色线阵"
    if res_w:
        if res_w >= 16000:
            category = f"{category}-16K+"
        elif res_w >= 8000:
            category = f"{category}-8K"
        elif res_w >= 4000:
            category = f"{category}-4K"
        elif res_w >= 2000:
            category = f"{category}-2K"

    res_text = f"{res_w}x{res_h}" if res_w and res_h else (str(res_w) if res_w else None)

    return {
        "model": model,
        "brand": "Chromasens",
        "brand_en": "Chromasens",
        "series": series,
        "category": category,
        "scan_type": scan_type,
        "product_name": model,
        "family": family,
        "product_series": product_series,
        "sensor": c.get("sensor") or c.get("sensorType"),
        "sensor_raw": c.get("sensorType"),
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": c.get("sensorSize"),
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": c.get("resolutionMP"),
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": f"{line_rate_khz} kHz" if line_rate_khz is not None else None,
        "interface": iface,
        "lens_mount": None,
        "tdi_stages": res_h if res_h and res_h > 1 else None,
        "spectrum": ",".join(spectrum) if spectrum else None,
        "url": link or None,
        "docs_url": None,
        "source": source,
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "Allied Vision line-scan (Chromasens portfolio)",
        "av_id": c.get("id"),
    }


def discover_and_fetch() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    all_raw: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []

    for family, url in FAMILIES:
        print(f"[family] {family} {url}", flush=True)
        try:
            data = http_get_json(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        safe = re.sub(r"[^\w\-]+", "_", family)
        (RAW_DIR / f"cameradata_{safe}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        cams = data.get("cameras") or []
        print(f"  cameras {len(cams)}", flush=True)
        for c in cams:
            if not isinstance(c, dict):
                continue
            c["_family_hint"] = family
            c["_source"] = url
            all_raw.append(c)
            row = map_camera(
                c, family_hint=family, scraped_at=scraped_at, source=url
            )
            if row:
                rows.append(row)
        time.sleep(0.35)

    (RAW_DIR / "all_cameras_raw.json").write_text(
        json.dumps(all_raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[fetch] rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_cameras_raw.json"
    if not path.exists():
        raise FileNotFoundError("all_cameras_raw.json missing — run full scrape")
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for c in raw:
        row = map_camera(
            c,
            family_hint=c.get("_family_hint") or c.get("productFamilyName") or "Chromasens",
            scraped_at=scraped_at,
            source=c.get("_source") or "cache",
        )
        if row:
            rows.append(row)
    print(f"[cache] raw={len(raw)} rows={len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "line_rate_khz", "interface", "pixel_um", "url")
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
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "chromasens_linescan_cameras.json"
    cpath = CLEAN_DIR / "chromasens_linescan_cameras.csv"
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
                "brand": "Chromasens",
                "brand_alias": ["CHROMASENSE", "Chromasens", "Allied Vision Line Scan"],
                "count": len(rows),
                "scraped_at": rows[0]["scraped_at"] if rows else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "产品族"),
        ("product_series", "子系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("color", "颜色"),
        ("interface", "接口"),
        ("spectrum", "光谱"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Chromasens线阵"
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(len(rows), 1) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 32

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Chromasens（Allied Vision 线扫）— allPIXA / chromaPIXA / 3DPIXA"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: alliedvision.com line-scan-cameras/*/cameradata"
    ws2["A8"] = "说明: Chromasens 已并入 Allied Vision；本表为线阵产品"
    ws2["A10"] = "系列"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "chromasens_linescan_cameras.xlsx"
    out2 = DESKTOP / "Chromasens_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Chromasens_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Chromasens line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "chromasens_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] scan_type", Counter(r.get("scan_type") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} res={s.get('res_text')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
