"""
Teledyne DALSA line-scan / TDI camera adapter.

Scrapes Teledyne Vision Solutions Model Finder (Line Scan filter).
Keeps DALSA families: Linea*, Piranha*, AxCIS, Tetra, Kaleido, OctoPlus.

Does NOT overwrite area-scan outputs (dalsa_cameras.*).

Usage:
  python -m scrapers.brands.dalsa.adapter_linescan
  python -m scrapers.brands.dalsa.adapter_linescan --from-cache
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

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from playwright.sync_api import sync_playwright

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import normalize_interface  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

MODEL_FINDER = (
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/"
    "?f4872=Line%20Scan"
)
RAW_DIR = _ROOT / "storage" / "raw" / "dalsa"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# DALSA line-scan / TDI / CIS families
KEEP_LINE_RE = re.compile(
    r"Linea|Piranha|AxCIS|Tetra|Kaleido|OctoPlus|Octoplus",
    re.I,
)
EXCLUDE_LINE_RE = re.compile(
    r"Blackfly|Grasshopper|Oryx|Dragonfly|Firefly|Forge|"
    r"PIXIS|PyLoN|Pylon\s*IR|Prime|Kinetix|COSMOS|LANSIS|NIRvana|SOPHIA|"
    r"Genie\s*Nano|Falcon4|\bLT Series\b|BOA\b",
    re.I,
)

# Ordering codes: LA-*, LA-CM-*, LA-HS-*, P4-*, AX-*, etc.
MODEL_RE = re.compile(
    r"\b("
    r"LA-[A-Z0-9\-]+|"  # Linea / Linea Lite / Linea2 / Linea ML / HS order codes
    r"P[34]-[A-Z0-9\-]+|"  # Piranha4 / Piranha3
    r"Piranha[A-Z0-9\-]*|"
    r"AX-[A-Z0-9\-]+|"  # AxCIS
    r"TT-[A-Z0-9\-]+|"  # Tetra (if coded)
    r"TE-[A-Z0-9\-]+|"
    r"KL-[A-Z0-9\-]+|"  # Kaleido
    r"OP-[A-Z0-9\-]+|"  # OctoPlus
    r"[A-Z]{2}-[A-Z0-9]{2,}-[A-Z0-9\-]+"  # generic XX-YY-...
    r")\b",
    re.I,
)


def series_from_line_model(product_line: str, model: str) -> str:
    pl = (product_line or "").strip()
    m = (model or "").upper()
    # Prefer explicit product-line label from finder
    if pl:
        pl0 = pl.split("\n")[0].strip()
        if KEEP_LINE_RE.search(pl0):
            return pl0
    if re.search(r"Linea\s*HS2", pl, re.I) or "HS2" in m:
        return "Linea HS2"
    if re.search(r"Linea\s*HS", pl, re.I) or re.search(r"LA-HS|LA-CM-08K", m):
        return "Linea HS"
    if re.search(r"Linea\s*ML", pl, re.I):
        return "Linea ML"
    if re.search(r"Linea\s*Lite", pl, re.I):
        return "Linea Lite"
    if re.search(r"Linea\s*SWIR", pl, re.I) or "SWIR" in pl.upper():
        return "Linea SWIR"
    if re.search(r"Linea2", pl, re.I):
        return "Linea2"
    if re.search(r"\bLinea\b", pl, re.I) or m.startswith("LA-"):
        return "Linea"
    if re.search(r"Piranha\s*4|Piranha4", pl, re.I) or m.startswith("P4-"):
        return "Piranha4"
    if re.search(r"Piranha", pl, re.I) or m.startswith("P3-"):
        return "Piranha"
    if re.search(r"AxCIS", pl, re.I) or m.startswith("AX-"):
        return "AxCIS"
    if re.search(r"Tetra", pl, re.I):
        return "Tetra"
    if re.search(r"Kaleido", pl, re.I):
        return "Kaleido"
    if re.search(r"Octo", pl, re.I):
        return "OctoPlus"
    return pl.split("\n")[0].strip() or "DALSA Line Scan"


def color_from_spectrum_or_model(spectrum: str | None, model: str) -> tuple[str | None, str | None]:
    sp = (spectrum or "").strip().lower()
    if "mono" in sp:
        return "Mono", "黑白"
    if "color" in sp or "colour" in sp or "rgb" in sp:
        return "Color", "彩色"
    if "swir" in sp:
        return "SWIR", "SWIR"
    if "nir" in sp:
        return "NIR", "NIR"
    if "polar" in sp:
        return "Polarization", "偏振"
    if "multi" in sp or "spectral" in sp:
        return "Multispectral", "多光谱"
    m = (model or "").upper()
    if "SWIR" in m:
        return "SWIR", "SWIR"
    if re.search(r"[-_]C\d|[-_]C$|COLOR|RGB", m):
        return "Color", "彩色"
    if re.search(r"[-_]M\d|[-_]M$|MONO", m):
        return "Mono", "黑白"
    return None, None


def map_interface(raw: str | None, product_line: str, model: str) -> str | None:
    if raw:
        s = raw.strip()
        low = s.lower()
        if "camera link hs" in low or "clhs" in low:
            return "CLHS"
        if "camera link" in low or low in {"cl"}:
            return "CL"
        if "coax" in low or "cxp" in low:
            if "12" in low:
                return "CXP12"
            if "6" in low:
                return "CXP6"
            return "CXP"
        if "10" in low and "gige" in low:
            return "10GigE"
        if "5" in low and "gige" in low:
            return "5GigE"
        if "gige" in low or "gigabit" in low:
            return "GigE"
        if "usb3" in low or "usb 3" in low:
            return "USB3"
        return normalize_interface(s) or s
    pl = f"{product_line or ''} {model or ''}".lower()
    if "clhs" in pl or "camera link hs" in pl:
        return "CLHS"
    if "cxp" in pl:
        return "CXP"
    if "10gige" in pl or "10g" in pl:
        return "10GigE"
    if "gige" in pl:
        return "GigE"
    if "camera link" in pl or re.search(r"\bcl\b", pl):
        return "CL"
    return None


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    """
    Parse line rate text → (kHz numeric, original).
    Examples: '80 kHz', '60 kHz x 3', '140 kHz', '70'
    """
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s.lower() in {"n/a", "-", "—"}:
        return None, s
    # take first number as kHz (or Hz if huge)
    m = re.search(r"([\d.,]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "hz" and val > 1000:
        val = val / 1000.0
    # multi-line note e.g. x3 kept in text
    return val, s


def parse_h_resolution(raw: str | None) -> tuple[int | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip().replace(",", "")
    m = re.search(r"(\d{3,6})", s)
    if not m:
        return None, s
    try:
        return int(m.group(1)), s
    except ValueError:
        return None, s


def parse_product_cell(text: str) -> tuple[str, str]:
    parts = [p.strip() for p in (text or "").split("\n") if p.strip()]
    if not parts:
        return "", ""
    line = parts[0]
    model = ""
    for p in reversed(parts):
        m = MODEL_RE.search(p)
        if m:
            model = m.group(1)
            break
        if re.match(r"^[A-Z0-9][A-Z0-9\-]{5,}$", p, re.I):
            model = p
            break
    if not model:
        model = parts[-1]
    return line, model


def is_dalsa_linescan_row(product_text: str) -> bool:
    if EXCLUDE_LINE_RE.search(product_text) and not KEEP_LINE_RE.search(product_text):
        return False
    if KEEP_LINE_RE.search(product_text):
        return True
    m = MODEL_RE.search(product_text)
    if m:
        code = m.group(1).upper()
        if code.startswith(("LA-", "P4-", "P3-", "AX-", "TT-", "TE-", "KL-", "OP-")):
            return True
    return False


def scrape_model_finder(timeout_ms: int = 120000) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        print("[nav]", MODEL_FINDER, flush=True)
        page.goto(MODEL_FINDER, wait_until="domcontentloaded", timeout=timeout_ms)
        time.sleep(7)
        # ensure Line Scan filter active (URL already sets it; click if needed)
        try:
            page.get_by_text(re.compile(r"^Line\s*Scan$", re.I)).first.click(timeout=4000)
            time.sleep(2)
        except Exception:
            pass
        for _ in range(55):
            page.mouse.wheel(0, 4000)
            time.sleep(0.15)
        time.sleep(2)

        raw_rows = page.evaluate(
            """() => {
            const out = [];
            document.querySelectorAll('table tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                if (cells.length >= 5) out.push(cells);
            });
            return out;
        }"""
        )
        (RAW_DIR / "linescan_finder_rows.json").write_text(
            json.dumps(raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[dom] table rows: {len(raw_rows)}", flush=True)

        links = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        model_urls: dict[str, str] = {}
        for href in links:
            m = re.search(r"model=([A-Za-z0-9\-]+)", href)
            if m:
                model_urls[m.group(1).upper()] = href.split("#")[0]
            if re.search(r"linea|piranha|axcis|tetra|kaleido|octoplus", href, re.I):
                m2 = re.search(r"/([A-Z0-9\-]{6,})/?$", href, re.I)
                if m2:
                    model_urls.setdefault(m2.group(1).upper(), href.split("#")[0])
        browser.close()

    return map_rows(raw_rows, model_urls)


def map_rows(
    raw_rows: list[list[str]],
    model_urls: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    model_urls = model_urls or {}
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for cells in raw_rows:
        if not cells:
            continue
        joined = " ".join(cells).lower()
        if "product" in joined and ("line rate" in joined or "h. resolution" in joined):
            continue  # header
        if cells[0].strip().lower() == "product":
            continue

        product_text = cells[0] if cells else ""
        if not is_dalsa_linescan_row(product_text):
            continue
        line, model = parse_product_cell(product_text)
        if not model or len(model) < 4:
            continue
        if re.search(r"BFS-|BFLY-|GS3-|ORX-|FFY-|PIXIS", model, re.I):
            continue

        # columns: Product | H.Res | Line Rate | Pixel | Interface | Spectrum | ...
        h_res = line_rate_raw = pixel = iface = spectrum = None
        if len(cells) >= 6:
            h_res = cells[1]
            line_rate_raw = cells[2]
            try:
                pixel = float(str(cells[3]).replace(",", ""))
            except ValueError:
                pixel = None
            iface = cells[4]
            spectrum = cells[5]
        elif len(cells) >= 5:
            h_res = cells[1]
            line_rate_raw = cells[2]
            try:
                pixel = float(str(cells[3]).replace(",", ""))
            except ValueError:
                pixel = None
            iface = cells[4]

        res_w, res_text = parse_h_resolution(h_res)
        line_rate_khz, line_rate_text = parse_line_rate(line_rate_raw)
        color, color_zh = color_from_spectrum_or_model(spectrum, model)
        series = series_from_line_model(line, model)
        url = model_urls.get(model.upper())
        if not url:
            # product family landing pages
            if re.search(r"AxCIS", line, re.I):
                url = f"https://www.teledynevisionsolutions.com/products/axcis/?model={model}"
            elif re.search(r"Piranha", line, re.I):
                url = f"https://www.teledynevisionsolutions.com/products/piranha4/?model={model}"
            elif re.search(r"Linea", line, re.I):
                url = f"https://www.teledynevisionsolutions.com/products/linea/?model={model}"
            else:
                url = MODEL_FINDER

        # multi-line rate note
        remark_parts = []
        if line_rate_text and re.search(r"x\s*\d", line_rate_text, re.I):
            remark_parts.append(f"line_rate={line_rate_text}")
        if series in {"AxCIS"}:
            remark_parts.append("Contact Image Sensor / CIS")

        rows.append(
            {
                "model": model,
                "brand": "DALSA",
                "brand_en": "Teledyne DALSA",
                "series": series,
                "product_line": line,
                "category": "线阵",
                "scan_type": "line-scan",
                "sensor": None,
                "sensor_raw": None,
                "chip_vendor_guess": None,
                "res_w": res_w,
                "res_h": 1,  # line scan
                "res_text": res_text or (str(res_w) if res_w else None),
                "pixel_um": pixel,
                "optical_format": None,
                "shutter": None,  # line scan N/A / global-ish
                "color": color,
                "color_zh": color_zh,
                "mp": None,  # not meaningful for line
                "fps": None,
                "line_rate_khz": line_rate_khz,
                "line_rate_text": line_rate_text,
                "interface": map_interface(iface, line, model),
                "lens_mount": None,
                "url": url,
                "docs_url": None,
                "source": "teledynevisionsolutions.com/modelselector?Line Scan",
                "status": "online_model_finder",
                "scraped_at": scraped_at,
                "remark": "; ".join(remark_parts) if remark_parts else "Finder 无线阵宽高芯片PN；可详情页 enrich",
            }
        )
    print(f"[map] dalsa line-scan rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    path = RAW_DIR / "linescan_finder_rows.json"
    if not path.exists():
        raise FileNotFoundError(f"cache missing: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    print(f"[cache] {path} rows={len(raw)}", flush=True)
    return map_rows(raw)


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
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "dalsa_linescan_cameras.json"
    cpath = CLEAN_DIR / "dalsa_linescan_cameras.csv"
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
                "brand": "DALSA",
                "category": "line-scan",
                "count": len(rows),
                "source": "modelselector Line Scan",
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
            write_chips(build_index(with_s), prefix="dalsa_linescan_sensors")
        else:
            print("[chip] no sensor PN in finder — skip", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("brand_en", "品牌英文"),
        ("series", "系列"),
        ("product_line", "产品线"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("sensor", "传感器"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("optical_format", "光学尺寸"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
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
    ws.title = "DALSA线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")  # distinguish from area-scan blue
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
    ws.column_dimensions["E"].width = 18

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Teledyne DALSA — 线阵 / TDI / CIS（Model Finder Line Scan）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = "数据来源: teledynevisionsolutions.com modelselector (Line Scan)"
    ws2["A9"] = "含: Linea/HS/ML/Lite/SWIR/HS2, Piranha4, AxCIS, Tetra, Kaleido, OctoPlus"
    ws2["A10"] = "排除: Pylon IR 等非 DALSA 工业线阵；面阵请用 dalsa.adapter"
    ws2["A12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(25), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "dalsa_linescan_cameras.xlsx"
    out2 = DESKTOP / "DALSA_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "DALSA_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Teledyne DALSA line-scan from Model Finder")
    ap.add_argument("--timeout", type=int, default=120000)
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = scrape_model_finder(timeout_ms=args.timeout)
    write_outputs(rows)

    clean = json.loads((CLEAN_DIR / "dalsa_linescan_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} res={s.get('res_w')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')} series={s.get('series')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
