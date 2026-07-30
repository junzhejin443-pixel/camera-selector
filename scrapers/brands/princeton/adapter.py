"""
Teledyne Princeton Instruments (PI) scientific camera adapter.

Source: product family pages on teledynevisionsolutions.com

Usage:
  python -m scrapers.brands.princeton.adapter
  python -m scrapers.brands.princeton.adapter --from-cache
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
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)

BASE = "https://www.teledynevisionsolutions.com"
RAW_DIR = _ROOT / "storage" / "raw" / "princeton"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

PRODUCTS = [
    ("COSMOS", "cosmos", "scientific-cmos"),
    ("BLAZE", "blaze", "spectroscopy-ccd"),
    ("NIRvana", "nirvana", "swir-ingaas"),
    ("SOPHIA", "sophia", "scientific-ccd"),
    ("PIXIS", "pixis", "scientific-ccd"),
    ("ProEM", "proem", "emccd"),
    ("PI-MTE3", "pi_mte3", "xray-ccd"),
    ("PyLoN", "pylon", "scientific-ccd"),
    ("PI-MAX 4", "pi_max4", "iccd"),
    ("KURO", "kuro", "scmos"),
    ("PyLoN IR", "pylon_ir", "swir-line"),
    ("SCION", "scion", "swir-ingaas"),
    ("LANSIS", "lansis", "scientific-ccd"),
]

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def http_get(url: str, tries: int = 4) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=55, allow_redirects=True)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def split_product(text: str) -> tuple[str, str | None]:
    """'COSMOS-8k COSMOS-8k' / 'BLAZE 100HRX BLZ-100HRX' → name, sku."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    t = re.sub(r"\s+In Production.*$", "", t, flags=re.I)
    t = re.sub(r"\s+Request Info.*$", "", t, flags=re.I)
    t = re.sub(r"\s+Discontinued.*$", "", t, flags=re.I)
    # SKU-like tokens: COSMOS-8k, BLZ-100HRX, PIX-400, PM4-1024i, NRL-640
    m = re.search(
        r"\b((?:COSMOS|BLZ|NRL|NRV|NIRvana|SOP|SOHPIA|PIX|PROHS|PRO|MTE3|PYL|PYR|PM4|KURO|"
        r"SCION|LANSIS|PI-MAX|PI-MTE)[A-Z0-9\-_/]*)\b",
        t,
        re.I,
    )
    # prefer last SKU-looking token
    tokens = re.findall(
        r"\b([A-Z]{2,}[A-Z0-9\-]*\d[A-Z0-9\-]*(?:[A-Z0-9\-/]+)*)\b", t, re.I
    )
    sku = None
    if tokens:
        # take the most "sku-like" (has digits and hyphen or ends with code)
        for tok in reversed(tokens):
            if re.search(r"\d", tok) and (len(tok) >= 5 or "-" in tok):
                sku = tok
                break
        if not sku:
            sku = tokens[-1]
    name = t
    if sku and sku in t:
        # name is often first occurrence / display name before SKU
        parts = t.split()
        # if duplicated name sku, keep first unique
        if len(parts) >= 2 and parts[0] == parts[1]:
            name = parts[0]
        else:
            name = t.replace(sku, "").strip() or t
            name = re.sub(r"\s{2,}", " ", name).strip()
    if not name:
        name = sku or t
    return name, sku


def parse_res(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    s = str(raw).replace("×", "x").replace("X", "x")
    # 8120 x 8120
    m = re.search(r"(\d{3,5})\s*x\s*(\d{3,5})", s)
    if m:
        return int(m.group(1)), int(m.group(2)), f"{m.group(1)}x{m.group(2)}"
    return parse_resolution_hv(s)


def parse_pixel(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("μ", "u").replace("µ", "u")
    m = re.search(r"([\d.]+)\s*um", s, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"([\d.]+)\s*[x×]\s*([\d.]+)", s)
    if m:
        return float(m.group(1))
    return parse_pixel_um(raw)


def parse_fps_field(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    # 18 fps / 250 fps / 1650 spectra/sec / 700 Hz
    m = re.search(r"([\d.]+)\s*fps", s, re.I)
    if m:
        return float(m.group(1)), s
    m = re.search(r"([\d.]+)\s*spectra\s*/\s*sec", s, re.I)
    if m:
        return float(m.group(1)), s
    m = re.search(r"([\d.]+)\s*Hz", s, re.I)
    if m:
        return float(m.group(1)), s
    return parse_fps(s), s


def res_from_fov(fov: str | None, pixel: float | None) -> tuple[int | None, int | None, str | None]:
    if not fov or not pixel:
        return None, None, None
    m = re.search(r"([\d.]+)\s*[x×]\s*([\d.]+)\s*mm", str(fov), re.I)
    if not m:
        # FOV cell sometimes is already resolution
        return parse_res(fov)
    try:
        w_mm, h_mm = float(m.group(1)), float(m.group(2))
        res_w = int(round(w_mm * 1000 / pixel))
        res_h = int(round(h_mm * 1000 / pixel))
        if 64 <= res_w <= 20000 and 1 <= res_h <= 20000:
            return res_w, res_h, f"{res_w}x{res_h}"
    except (ValueError, ZeroDivisionError):
        pass
    return None, None, None


def map_interface(family_kv: dict[str, str], series: str, model: str) -> str | None:
    blob = " ".join(family_kv.values()) + f" {series} {model}"
    low = blob.lower()
    if "usb 3.1" in low or "usb3.1" in low:
        return "USB3.1"
    if "usb 3" in low or "usb3" in low:
        return "USB3"
    if "gige" in low:
        return "GigE"
    if "cameralink" in low:
        return "CL"
    # defaults by series
    if series in {"BLAZE", "SOPHIA", "PIXIS", "ProEM", "PyLoN", "LANSIS", "KURO"}:
        return "USB3"
    if series in {"PI-MAX 4", "COSMOS"}:
        return "GigE" if series == "PI-MAX 4" else None
    return None


def map_color(series: str, spectrum: str | None, model: str) -> tuple[str, str]:
    blob = f"{series} {spectrum or ''} {model}".lower()
    if "swir" in blob or "nir" in blob or "ingaas" in blob or "mct" in blob:
        return "SWIR", "SWIR"
    if "uv" in blob:
        return "UV", "UV"
    if "x-ray" in blob or "xray" in blob or "mte" in blob:
        return "X-ray", "X射线"
    return "Mono", "黑白"


def category_from(kind: str, series: str) -> str:
    m = {
        "scientific-cmos": "科学sCMOS",
        "scmos": "科学sCMOS",
        "scientific-ccd": "科学CCD",
        "spectroscopy-ccd": "光谱CCD",
        "emccd": "EMCCD",
        "iccd": "ICCD",
        "swir-ingaas": "SWIR/InGaAs",
        "swir-line": "SWIR线阵",
        "xray-ccd": "科学X射线",
    }
    return m.get(kind, f"科学相机-{series}")


def parse_product_tables(
    soup: BeautifulSoup, *, series: str, kind: str, url: str, family_kv: dict[str, str]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if len(trs) < 2:
            continue
        headers = [c.get_text(" ", strip=True) for c in trs[0].find_all(["th", "td"])]
        hlow = [h.lower() for h in headers]
        if not any("product" in h for h in hlow):
            continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(hlow):
                    if n == h or n in h:
                        return i
            return None

        i_prod = col("product")
        if i_prod is None:
            continue
        i_res = col("resolution")
        i_fps = col("fps", "speed", "frame")
        i_pix = col("pixel size", "pixel")
        i_dark = col("dark current")
        i_noise = col("read noise")
        i_fov = col("fov")
        i_qe = col("qe")
        i_spectrum = col("spectrum")
        i_status = col("status")
        i_sensor = col("sensor")

        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_prod:
                continue
            prod = cells[i_prod].strip()
            if not prod or prod.lower() == "product":
                continue
            # empty all specs (broken MTE rows)
            name, sku = split_product(prod)
            # skip typo-only rows without codes
            if not name and not sku:
                continue

            def cell(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip()
                return v or None

            res_w = res_h = res_text = None
            res_raw = cell(i_res) or cell(i_fov)
            if res_raw and re.search(r"\d+\s*[x×]\s*\d+", res_raw):
                # distinguish FOV mm vs pixels: if has mm treat as FOV
                if re.search(r"mm", res_raw, re.I) and not re.search(
                    r"^\d{3,5}\s*[x×]\s*\d{3,5}$", res_raw.replace(" ", "")
                ):
                    pass
                else:
                    # PIXIS 400 row has FOV col as 1340 x 400 (pixels mislabeled)
                    if re.search(r"^\d{3,5}\s*[x×]\s*\d{2,5}", res_raw.strip()):
                        res_w, res_h, res_text = parse_res(res_raw)

            pixel = parse_pixel(cell(i_pix))
            if res_w is None:
                fov = cell(i_fov) if i_fov is not None else cell(i_res)
                if fov and pixel:
                    res_w, res_h, res_text = res_from_fov(fov, pixel)
                elif fov:
                    res_w, res_h, res_text = parse_res(fov)

            fps, fps_text = parse_fps_field(cell(i_fps))
            spectrum = cell(i_spectrum)
            color, color_zh = map_color(series, spectrum, name)
            iface = map_interface(family_kv, series, name)
            status = "online"
            st = cell(i_status) or ""
            if re.search(r"discontinu", st, re.I):
                status = "discontinued"

            model = sku or name
            # clean model
            model = re.sub(r"\s+", " ", model).strip()
            product_name = name if name != model else (sku or name)

            scan_type = "area-scan"
            if kind == "swir-line" or "pylon-ir" in model.lower() or "pyr-" in model.lower():
                scan_type = "line-scan"
            # BLAZE is spectroscopy (often tall thin array) — still area-ish but 1D readout
            if series == "BLAZE" and res_h and res_h <= 400 and res_w and res_w > res_h * 2:
                scan_type = "spectroscopy"

            mp = None
            if res_w and res_h:
                mp = round(res_w * res_h / 1e6, 3)

            out.append(
                {
                    "model": model,
                    "brand": "PI",
                    "brand_en": "Princeton Instruments",
                    "series": series,
                    "category": category_from(kind, series),
                    "scan_type": scan_type,
                    "product_name": product_name,
                    "family": series,
                    "sku": sku,
                    "sensor": cell(i_sensor),
                    "sensor_raw": cell(i_sensor),
                    "chip_vendor_guess": "Teledyne / Princeton",
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel,
                    "optical_format": cell(i_fov) if cell(i_fov) and "mm" in (cell(i_fov) or "") else None,
                    "shutter": None,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": fps,
                    "fps_text": fps_text,
                    "line_rate_khz": None,
                    "interface": iface,
                    "lens_mount": None,
                    "qe": cell(i_qe),
                    "read_noise": cell(i_noise),
                    "dark_current": cell(i_dark),
                    "spectrum": spectrum,
                    "url": url,
                    "docs_url": None,
                    "source": url,
                    "status": status,
                    "scraped_at": date.today().isoformat(),
                    "remark": f"Teledyne Princeton Instruments ({series})",
                }
            )
    return out


def parse_family_kv(soup: BeautifulSoup) -> dict[str, str]:
    kv: dict[str, str] = {}
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) == 2 and cells[0] and cells[1] and len(cells[0]) < 50:
                kv.setdefault(cells[0], cells[1])
    return kv


def discover_and_fetch() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, Any]] = []
    raw_blocks: list[dict[str, Any]] = []

    for series, slug, kind in PRODUCTS:
        url = f"{BASE}/products/{slug}/?vertical=tvs-princeton-instruments&segment=tvs"
        print(f"[product] {series} {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        (RAW_DIR / f"prod_{slug}.html").write_text(
            r.text[:700000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        family_kv = parse_family_kv(soup)
        rows = parse_product_tables(
            soup, series=series, kind=kind, url=url, family_kv=family_kv
        )
        print(f"  models {len(rows)}", flush=True)
        for row in rows:
            all_rows.append(row)
            raw_blocks.append(row)
        time.sleep(0.4)

    (RAW_DIR / "all_models.json").write_text(
        json.dumps(raw_blocks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[fetch] rows={len(all_rows)}", flush=True)
    return all_rows


def load_from_cache() -> list[dict[str, Any]]:
    path = RAW_DIR / "all_models.json"
    if not path.exists():
        raise FileNotFoundError("all_models.json missing")
    rows = json.loads(path.read_text(encoding="utf-8"))
    # refresh scraped_at
    today = date.today().isoformat()
    for r in rows:
        r["scraped_at"] = today
    print(f"[cache] rows={len(rows)}", flush=True)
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
                for f in ("res_w", "fps", "pixel_um", "interface", "read_noise")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return sorted(
        best.values(),
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "princeton_cameras.json"
    cpath = CLEAN_DIR / "princeton_cameras.csv"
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
    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("brand_en", "品牌EN"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_name", "产品名称"),
        ("sku", "SKU"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("optical_format", "成像面积"),
        ("fps", "帧率"),
        ("fps_text", "帧率原文"),
        ("color", "颜色"),
        ("interface", "接口"),
        ("qe", "量子效率"),
        ("read_noise", "读出噪声"),
        ("dark_current", "暗电流"),
        ("spectrum", "光谱"),
        ("url", "产品页"),
        ("status", "状态"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "PI科学相机"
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
    ws.column_dimensions["A"].width = 22

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Teledyne Princeton Instruments（PI）— 科学相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: teledynevisionsolutions.com Princeton Instruments products"
    ws2["A8"] = "说明: 科学 CCD/sCMOS/EMCCD/ICCD/InGaAs，非工业线扫面阵主流"
    ws2["A10"] = "系列"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "princeton_cameras.xlsx"
    out2 = DESKTOP / "PI_Princeton_科学相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "PI_Princeton_科学相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Princeton Instruments (PI) adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "princeton_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"fps={sum(1 for r in clean if r.get('fps') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} {s.get('res_text')} "
            f"fps={s.get('fps')} series={s.get('series')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
