"""
Gpixel (长光辰芯) line-scan / TDI image-sensor adapter.

Gpixel sells CMOS sensors (not finished cameras). This adapter collects
GL / GLR / GLT / GIR line-scan & TDI sensors for selection cross-reference.

Usage:
  python -m scrapers.brands.gpixel.adapter_linescan
  python -m scrapers.brands.gpixel.adapter_linescan --from-cache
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_pixel_um, parse_resolution_hv  # noqa: E402

BASE = "https://www.gpixel.com/en/"
LIST_URLS = [
    ("GL", f"{BASE}product_tabulation-1111.html"),
    ("GIR", f"{BASE}product_tabulation-1143.html"),
]

# Fallback known line-scan / TDI / SWIR line products (menu + list)
KNOWN_DETAILS: list[tuple[str, str, str]] = [
    # model, relative path, family
    ("GLR1202BSI-L", "pro_details_11318.html", "GLR"),
    ("GLR1002BSI-S", "pro_details_11316.html", "GLR"),
    ("GLR1402BSI-M", "pro_details_11290.html", "GLR"),
    ("GLR1205BSI-S", "pro_details_11261.html", "GLR"),
    ("GL7004", "pro_details_11259.html", "GL"),
    ("GL1402", "pro_details_11124.html", "GL"),
    ("GL3516", "pro_details_11123.html", "GL"),
    ("GL7008", "pro_details_11122.html", "GL"),
    ("GL3504", "pro_details_11118.html", "GL"),
    ("GL0402", "pro_details_11119.html", "GL"),
    ("GL0816", "pro_details_11120.html", "GL"),
    ("GLT5008BSI", "pro_details_11282.html", "GLT"),
    ("GLT5016BSI", "pro_details_11281.html", "GLT"),
    ("GLT5009BSI", "pro_details_11121.html", "GLT"),
    ("GIR2505", "pro_details_11302.html", "GIR"),
    ("GIR1201", "pro_details_11301.html", "GIR"),
]

RAW_DIR = _ROOT / "storage" / "raw" / "gpixel"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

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

MODEL_RE = re.compile(
    r"\b((?:GLT|GLR|GIR|GL)(?!UX)[A-Z0-9\-]+)\b",
    re.I,
)


def http_get(url: str, tries: int = 6) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=60)
            if r.status_code == 200:
                return r
            if r.status_code == 429:
                wait = 8 + i * 6
                print(f"  429 rate-limit, sleep {wait}s", flush=True)
                time.sleep(wait)
                last = RuntimeError(f"status {r.status_code}")
                continue
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(2 + i * 2)
    raise RuntimeError(f"GET failed {url}: {last}")


def is_linescan_model(model: str) -> bool:
    m = (model or "").upper()
    if m.startswith("GLUX"):
        return False
    if m.startswith(("GLT", "GLR", "GIR")):
        return True
    if m.startswith("GL") and re.match(r"^GL\d", m):
        return True
    return False


def family_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("GLT"):
        return "GLT"
    if m.startswith("GLR"):
        return "GLR"
    if m.startswith("GIR"):
        return "GIR"
    if m.startswith("GL"):
        return "GL"
    return "Gpixel"


def scan_type_from_family(family: str, model: str = "") -> str:
    f = (family or "").upper()
    m = (model or "").upper()
    if f == "GLT" or m.startswith("GLT"):
        return "TDI"
    if f == "GIR" or m.startswith("GIR"):
        return "SWIR-line"
    return "line-scan"


def discover_products() -> dict[str, dict[str, Any]]:
    """model -> {url, family, list_tag}"""
    found: dict[str, dict[str, Any]] = {}

    for list_tag, url in LIST_URLS:
        print(f"[list] {list_tag} {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        (RAW_DIR / f"list_{list_tag}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        n = 0
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "pro_details_" not in href:
                continue
            text = a.get_text(" ", strip=True)
            mm = re.search(
                r"\b((?:GLT|GLR|GIR|GL)(?!UX)[A-Z0-9\-]+)\b", text, re.I
            )
            if not mm:
                t = text.strip()
                if is_linescan_model(t):
                    model = t
                else:
                    continue
            else:
                model = mm.group(1)
            if not is_linescan_model(model):
                continue
            # GIR list page nav still contains GL links — only keep GIR* there
            if list_tag == "GIR" and not model.upper().startswith("GIR"):
                continue
            # GL list page: skip pure GIR (they live on GIR page)
            if list_tag == "GL" and model.upper().startswith("GIR"):
                continue
            fam = family_from_model(model)
            detail = urljoin(BASE, href)
            # prefer first discovery; don't overwrite GL with nav pollution
            if model in found and found[model].get("list_tag") != "known":
                continue
            found[model] = {
                "url": detail,
                "family": fam,
                "list_tag": list_tag,
                "card_text": text[:200],
            }
            n += 1
        print(f"  links matched ~{n}, unique total {len(found)}", flush=True)

    # merge known fallbacks
    for model, rel, fam in KNOWN_DETAILS:
        url = urljoin(BASE, rel)
        if model not in found:
            found[model] = {
                "url": url,
                "family": fam,
                "list_tag": "known",
                "card_text": "",
            }
        else:
            found[model].setdefault("family", fam)
            if not found[model].get("url"):
                found[model]["url"] = url

    print(f"[discover] products={len(found)}", flush=True)
    return found


def parse_detail_specs(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    specs: dict[str, str] = {}
    for ll in soup.select("div.ll"):
        p1 = ll.select_one("p.p1")
        p2 = ll.select_one("p.p2")
        if not p1 or not p2:
            continue
        key = p1.get_text(" ", strip=True)
        val = p2.get_text("\n", strip=True)
        if key and val and key not in {"Flyer", "Datasheet", "View"}:
            specs[key] = val
    if soup.title:
        specs["_page_title"] = soup.title.get_text(strip=True)
    # product name heading
    h = soup.select_one("h1, .pro_name, .t1")
    if h:
        specs["_heading"] = h.get_text(" ", strip=True)
    # long description first paragraph with kHz / resolution
    for p in soup.find_all("p"):
        t = p.get_text(" ", strip=True)
        if len(t) > 80 and re.search(r"kHz|line scan|TDI", t, re.I):
            specs.setdefault("_description", t[:500])
            break
    return specs


def pick(specs: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in specs.items():
            if pk.startswith("_"):
                continue
            if k.lower() == pk.lower() or k.lower() in pk.lower():
                return pv
    return None


def parse_res(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    s = (
        str(raw)
        .replace("×", "x")
        .replace("X", "x")
        .replace("（", "(")
        .replace("）", ")")
        .replace("\xa0", " ")
    )
    # TDI: "P1: 8208 pixels x 256 stages"
    m_tdi = re.search(
        r"(\d+)\s*pixels?\s*x\s*(\d+)\s*stages?",
        s,
        re.I,
    )
    if m_tdi:
        w, stages = int(m_tdi.group(1)), int(m_tdi.group(2))
        return w, stages, f"{w}x{stages}"
    # 16384 (H) x 2 (V)
    m = re.search(
        r"(\d+)\s*(?:\([Hh]\))?\s*x\s*\(?\s*(\d+(?:\s*\+\s*\d+)?)\s*\)?\s*(?:\([Vv]\))?",
        s,
    )
    if m:
        w = int(m.group(1))
        h_part = m.group(2)
        # (256 + 32) → 288 or keep first band
        if "+" in h_part:
            parts = [int(x) for x in re.findall(r"\d+", h_part)]
            h = sum(parts) if parts else None
        else:
            h = int(h_part)
        return w, h, f"{w}x{h}" if h is not None else str(w)
    # "16 K" / "9.0 K" / "2K" / "8.2K" / "16.4K"
    m2 = re.search(r"([\d.]+)\s*K\b", s, re.I)
    if m2:
        k = float(m2.group(1))
        # 8.2K → 8208, 16.4K → 16416 approx via *1000 when fractional
        if abs(k - int(k)) > 0.05:
            w = int(round(k * 1000))
        else:
            table = {2: 2048, 4: 4096, 8: 8192, 9: 9072, 16: 16384}
            w = table.get(int(k), int(round(k * 1024)) if k < 32 else int(round(k)))
        return w, 1, s.strip()
    # "2048 pixels" / "8208 pixels"
    m3 = re.search(r"(\d{3,5})\s*pixels?", s, re.I)
    if m3:
        return int(m3.group(1)), 1, m3.group(1)
    return parse_resolution_hv(s)


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    vals: list[float] = []
    # "250 / 130 kHz", "120 kHz", "200k fps", "1M Hz"
    for m in re.finditer(
        r"((?:[\d.]+\s*/\s*)*[\d.]+)\s*k\s*(?:hz|fps)\b", s, re.I
    ):
        for n in re.findall(r"[\d.]+", m.group(1)):
            try:
                vals.append(float(n))
            except ValueError:
                pass
    for n in re.findall(r"([\d.]+)\s*M\s*(?:Hz|fps)\b", s, re.I):
        try:
            vals.append(float(n) * 1000.0)  # MHz line rate → kHz
        except ValueError:
            pass
    if vals:
        return max(vals), s
    return None, s


def parse_pixel(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("μ", "u").replace("µ", "u").replace("\xa0", " ")
    # 3.5 μm x 3.5 μm → 3.5
    m = re.search(r"([\d.]+)\s*um", s, re.I)
    if m:
        return float(m.group(1))
    return parse_pixel_um(raw)


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    if "sub-lvds" in low or "slvds" in low or "lvds" in low:
        return "Sub-LVDS"
    if "mipi" in low:
        return "MIPI"
    if "analog" in low:
        return "Analog"
    if "cameralink" in low:
        return "CL"
    return s[:50]


def map_color(raw: str | None, model: str = "") -> tuple[str | None, str | None]:
    blob = f"{raw or ''} {model}".lower()
    if "swir" in blob or model.upper().startswith("GIR"):
        return "SWIR", "SWIR"
    if "rgb" in blob or "color" in blob or "colour" in blob or "bayer" in blob:
        # mono+color both offered often
        if "mono" in blob:
            return "Mono/Color", "黑白/彩色"
        return "Color", "彩色"
    if "mono" in blob:
        return "Mono", "黑白"
    return "Mono", "黑白"


def map_product(
    model: str,
    specs: dict[str, str],
    *,
    family: str,
    url: str,
    scraped_at: str,
) -> dict[str, Any]:
    scan_type = scan_type_from_family(family, model)
    pix_raw = pick(specs, "Nr of Active Pixels", "Active Pixels", "Resolution")
    res_w, res_h, res_text = parse_res(pix_raw)
    if res_w is None:
        res_w, res_h, res_text = parse_res(pick(specs, "Resolution"))
    # card/description fallbacks for GLR style "2048 pixels"
    if res_w is None:
        for k in ("_description", "_heading", "_page_title"):
            res_w, res_h, res_text = parse_res(specs.get(k))
            if res_w:
                break

    rate_raw = pick(specs, "Max Line Rate", "Line Rate", "Max. Line Rate")
    if not rate_raw and specs.get("_description"):
        rate_raw = specs["_description"]
    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)

    pixel = parse_pixel(pick(specs, "Pixel Size"))
    iface = map_interface(pick(specs, "Output Format", "Interface"))
    color, color_zh = map_color(pick(specs, "Chroma", "Color"), model)
    shutter = pick(specs, "Shutter Type")
    optical = pick(specs, "Optical Format", "Photosensive Area", "Photosensitive Area")

    # TDI stages from vertical pixels / "256 stages" in pixel row
    tdi_stages = None
    if scan_type == "TDI":
        if res_h and res_h > 1:
            tdi_stages = res_h
        for blob in (
            pix_raw,
            pick(specs, "Nr of Active Pixels"),
            specs.get("_description") or "",
        ):
            if not blob:
                continue
            m = re.search(r"(\d+)\s*stages?", str(blob), re.I)
            if m:
                tdi_stages = int(m.group(1))
                break

    category = {
        "TDI": "TDI传感器",
        "SWIR-line": "SWIR线阵传感器",
        "line-scan": "线阵传感器",
    }.get(scan_type, "线阵传感器")
    if res_w:
        if res_w >= 12000:
            category = f"{category}-16K"
        elif res_w >= 7000:
            category = f"{category}-8K"
        elif res_w >= 3500:
            category = f"{category}-4K"
        elif res_w >= 1800:
            category = f"{category}-2K"

    product_name = (
        specs.get("_heading")
        or (specs.get("_page_title") or "").split("|")[0].strip()
        or f"{family} {model}"
    )

    return {
        "model": model,
        "brand": "长光辰芯",
        "brand_en": "Gpixel",
        "series": family,
        "category": category,
        "scan_type": scan_type,
        "product_kind": "sensor",
        "product_name": product_name,
        "family": family,
        "sensor": model,
        "sensor_raw": model,
        "chip_vendor_guess": "Gpixel",
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface,
        "lens_mount": None,
        "tdi_stages": tdi_stages,
        "adc_bit": pick(specs, "ADC"),
        "full_well": pick(specs, "Full Well Capacity"),
        "dynamic_range": pick(specs, "Dynamic Range"),
        "package": pick(specs, "Package"),
        "availability": pick(specs, "Availability"),
        "url": url,
        "docs_url": None,
        "source": url,
        "status": "online",
        "scraped_at": scraped_at,
        "remark": (specs.get("_description") or "")[:200] or None,
    }


def discover_and_fetch() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    products = discover_products()
    rows: list[dict[str, Any]] = []
    all_specs: list[dict[str, Any]] = []

    for i, (model, meta) in enumerate(sorted(products.items()), 1):
        url = meta["url"]
        print(f"[detail] {i}/{len(products)} {model} {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        safe = re.sub(r"[^\w\-]+", "_", model)
        (RAW_DIR / f"detail_{safe}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        specs = parse_detail_specs(r.text)
        specs["_model"] = model
        specs["_family"] = meta.get("family") or family_from_model(model)
        specs["_url"] = url
        all_specs.append(specs)
        row = map_product(
            model,
            specs,
            family=specs["_family"],
            url=url,
            scraped_at=scraped_at,
        )
        rows.append(row)
        time.sleep(1.2)

    (RAW_DIR / "all_spec_blocks.json").write_text(
        json.dumps(all_specs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[fetch] rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_spec_blocks.json"
    if not path.exists():
        raise FileNotFoundError("all_spec_blocks.json missing — run full scrape")
    blocks = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for b in blocks:
        model = b.get("_model") or ""
        if not model:
            continue
        row = map_product(
            model,
            b,
            family=b.get("_family") or family_from_model(model),
            url=b.get("_url") or "",
            scraped_at=scraped_at,
        )
        rows.append(row)
    print(f"[cache] blocks={len(blocks)} rows={len(rows)}", flush=True)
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
                for f in ("res_w", "line_rate_khz", "interface", "pixel_um")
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
    # sensors only — do not use *_cameras naming
    jpath = CLEAN_DIR / "gpixel_linescan_sensors.json"
    cpath = CLEAN_DIR / "gpixel_linescan_sensors.csv"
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
                "brand": "Gpixel",
                "brand_zh": "长光辰芯",
                "category": "line-scan/TDI/SWIR sensors",
                "product_kind": "sensor",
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
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_kind", "产品类型"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线/TDI)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("tdi_stages", "TDI级数"),
        ("color", "颜色"),
        ("interface", "接口"),
        ("shutter", "快门"),
        ("optical_format", "光学尺寸"),
        ("adc_bit", "ADC"),
        ("full_well", "满阱"),
        ("dynamic_range", "动态范围"),
        ("package", "封装"),
        ("availability", "供货状态"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "长光辰芯线阵传感器"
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
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["H"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "长光辰芯 Gpixel — 线阵/TDI/SWIR 传感器（非整机相机）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"型号数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: gpixel.com/en product GL + GIR"
    ws2["A8"] = "说明: 传感器原厂规格，供线阵相机选型交叉对照"
    ws2["A10"] = "扫描类型"
    for i, (k, v) in enumerate(Counter(r.get("scan_type") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "系列"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G10"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "gpixel_linescan_sensors.xlsx"
    out2 = DESKTOP / "长光辰芯_线阵传感器列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "长光辰芯_线阵传感器列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Gpixel line-scan/TDI sensor adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "gpixel_linescan_sensors.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] scan_type", Counter(r.get("scan_type") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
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
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')} type={s.get('scan_type')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
