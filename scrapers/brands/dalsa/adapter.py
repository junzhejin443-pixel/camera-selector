"""
Teledyne DALSA area-scan camera adapter.

Scrapes Teledyne Vision Solutions Model Finder (Area Scan filter) and keeps
DALSA families: Genie Nano, Falcon4, LT Series.

Usage:
  python -m scrapers.brands.dalsa.adapter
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

from scrapers.lib.normalize import normalize_interface, parse_fps  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

MODEL_FINDER = (
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/"
    "?f4872=Area%20Scan"
)
RAW_DIR = _ROOT / "storage" / "raw" / "dalsa"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Product line / model keep list for Teledyne DALSA industrial area scan
KEEP_LINE_RE = re.compile(
    r"Genie\s*Nano|Falcon4|Falcon\s*4|\bLT Series\b",
    re.I,
)
# Exclude FLIR IIS / scientific even if string accidentally matches
EXCLUDE_LINE_RE = re.compile(
    r"Blackfly|Grasshopper|Oryx|Dragonfly|Firefly|Forge|"
    r"PIXIS|PyLoN|Prime|Kinetix|COSMOS|LANSIS|NIRvana|SOPHIA|"
    r"Linea|Piranha|AxCIS|BOA\b",
    re.I,
)

MODEL_RE = re.compile(
    r"\b("
    r"G[2356]-[A-Z0-9\-]+|"  # Genie Nano ordering codes G3-GM10-...
    r"FA-[A-Z0-9\-]+|"  # Falcon
    r"LT-[A-Z0-9\-]+|"  # LT series
    r"G[2356][A-Z0-9\-]+"
    r")\b",
    re.I,
)


def series_from_line_model(product_line: str, model: str) -> str:
    pl = product_line or ""
    m = (model or "").upper()
    if re.search(r"Genie\s*Nano", pl, re.I) or m.startswith("G3-") or m.startswith("G2-"):
        if "5GigE" in pl or "5G" in pl:
            return "Genie Nano 5GigE"
        if "10GigE" in pl or "10G" in pl:
            return "Genie Nano 10GigE"
        if "CXP" in pl or "-CXP" in m or "CXP" in m:
            return "Genie Nano CXP"
        if "CL" in pl or "-CL" in pl:
            return "Genie Nano CL"
        return "Genie Nano"
    if re.search(r"Falcon", pl, re.I) or m.startswith("FA-"):
        return "Falcon4"
    if re.search(r"LT Series", pl, re.I) or m.startswith("LT-"):
        if "Board" in pl:
            return "LT Board"
        return "LT Series"
    return pl.split("\n")[0].strip() or "DALSA"


def color_from_spectrum_or_model(spectrum: str | None, model: str) -> tuple[str | None, str | None]:
    sp = (spectrum or "").strip().lower()
    if "mono" in sp:
        return "Mono", "黑白"
    if "color" in sp or "colour" in sp:
        return "Color", "彩色"
    if "nir" in sp:
        return "NIR", "NIR"
    if "polar" in sp:
        return "Polarization", "偏振"
    if "swir" in sp:
        return "SWIR", "SWIR"
    m = (model or "").upper()
    # G3-GM10-M4095 mono / G3-GC30-C5105 color
    if re.search(r"[-_]M\d", m) or "-M-" in m or m.endswith("M") or "GM" in m.split("-")[1:2]:
        if re.search(r"-M\d{3,}|[-_]M$", m) or re.search(r"GM\d", m):
            return "Mono", "黑白"
    if re.search(r"[-_]C\d", m) or re.search(r"GC\d", m):
        return "Color", "彩色"
    # LT-C1610B color / LT-M...
    if re.search(r"LT-C", m):
        return "Color", "彩色"
    if re.search(r"LT-M", m):
        return "Mono", "黑白"
    if "FA-HM" in m or re.search(r"-M\d", m):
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
            return "CXP"
        if "10" in low and "gige" in low:
            return "10GigE"
        if "5" in low and "gige" in low:
            return "5GigE"
        if "gige" in low or "1 gige" in low or "gigabit" in low:
            return "GigE"
        if "usb3" in low or "usb 3" in low:
            return "USB3"
        return normalize_interface(s) or s
    pl = (product_line or "").lower()
    m = (model or "").upper()
    if "5gige" in pl or "5gig" in pl:
        return "5GigE"
    if "10gige" in pl:
        return "10GigE"
    if "cxp" in pl:
        return "CXP"
    if "nano-cl" in pl or pl.endswith("-cl"):
        return "CL"
    if "clhs" in pl or "falcon" in pl:
        return "CLHS"
    if "usb" in pl:
        return "USB3"
    if "gige" in pl:
        return "GigE"
    return None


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
        if re.match(r"^[A-Z0-9][A-Z0-9\-]{4,}$", p, re.I):
            model = p
            break
    if not model:
        model = parts[-1]
    return line, model


def is_dalsa_row(product_text: str) -> bool:
    if EXCLUDE_LINE_RE.search(product_text) and not KEEP_LINE_RE.search(product_text):
        return False
    # must match keep families
    if KEEP_LINE_RE.search(product_text):
        # Genie Nano is clear; avoid matching random "nano" elsewhere
        if re.search(r"Genie", product_text, re.I):
            return True
        if re.search(r"Falcon", product_text, re.I):
            return True
        if re.search(r"\bLT Series\b", product_text, re.I):
            return True
    # model-only codes
    if MODEL_RE.search(product_text):
        m = MODEL_RE.search(product_text)
        code = (m.group(1) if m else "").upper()
        if code.startswith(("G2-", "G3-", "G5-", "G6-", "FA-", "LT-")):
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
        time.sleep(6)
        for _ in range(40):
            page.mouse.wheel(0, 4000)
            time.sleep(0.2)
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
        (RAW_DIR / "model_finder_rows.json").write_text(
            json.dumps(raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[dom] table rows: {len(raw_rows)}", flush=True)

        links = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        model_urls: dict[str, str] = {}
        for href in links:
            m = re.search(r"model=([A-Za-z0-9\-]+)", href)
            if m:
                model_urls[m.group(1).upper()] = href.split("#")[0]
            # product path with model-ish slug
            if re.search(r"genie-nano|falcon", href, re.I):
                m2 = re.search(r"/([A-Z0-9\-]{6,})/?$", href, re.I)
                if m2:
                    model_urls.setdefault(m2.group(1).upper(), href.split("#")[0])
        browser.close()

    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for cells in raw_rows:
        if not cells:
            continue
        joined = " ".join(cells).lower()
        if "product" in joined and "fps" in joined and "pixel" in joined:
            continue  # header
        product_text = cells[0] if cells else ""
        if not is_dalsa_row(product_text):
            continue
        line, model = parse_product_cell(product_text)
        if not model or len(model) < 4:
            continue
        # double-check not FLIR
        if re.search(r"BFS-|BFLY-|GS3-|ORX-|FFY-", model, re.I):
            continue

        mp = fps = pixel = iface = spectrum = None
        if len(cells) >= 6:
            try:
                mp = float(str(cells[1]).replace(",", ""))
            except ValueError:
                mp = None
            fps = parse_fps(cells[2])
            try:
                pixel = float(str(cells[3]).replace(",", ""))
            except ValueError:
                pixel = None
            iface = cells[4]
            spectrum = cells[5]

        color, color_zh = color_from_spectrum_or_model(spectrum, model)
        series = series_from_line_model(line, model)
        url = model_urls.get(model.upper())
        if not url:
            pl = line.lower()
            if "genie" in pl:
                url = (
                    "https://www.teledynevisionsolutions.com/products/genie-nano-1gige/"
                    f"?model={model}"
                )
            elif "falcon" in pl:
                url = (
                    "https://www.teledynevisionsolutions.com/products/falcon4-clhs/"
                    f"?model={model}"
                )

        rows.append(
            {
                "model": model,
                "brand": "DALSA",
                "brand_en": "Teledyne DALSA",
                "series": series,
                "product_line": line,
                "sensor": None,
                "sensor_raw": None,
                "chip_vendor_guess": None,
                "res_w": None,
                "res_h": None,
                "res_text": None,
                "pixel_um": pixel,
                "optical_format": None,
                "shutter": "Global",  # Genie Nano / Falcon4 marketing GS CMOS
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": map_interface(iface, line, model),
                "lens_mount": "Board" if "Board" in line else None,
                "url": url,
                "docs_url": None,
                "source": "teledynevisionsolutions.com/modelselector?Area Scan",
                "status": "online_model_finder",
                "scraped_at": scraped_at,
                "remark": "Finder 无分辨率宽高/芯片PN；可后续详情页 enrich",
            }
        )
    print(f"[map] dalsa area rows={len(rows)}", flush=True)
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
    jpath = CLEAN_DIR / "dalsa_cameras.json"
    cpath = CLEAN_DIR / "dalsa_cameras.csv"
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
                "brand": "DALSA",
                "count": len(rows),
                "source": "modelselector Area Scan",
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
            write_chips(build_index(with_s), prefix="dalsa_sensors")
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
        ("sensor", "传感器"),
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
    ws.title = "DALSA面阵"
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
    ws.column_dimensions["E"].width = 22

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Teledyne DALSA — 面阵工业相机（Model Finder Area Scan）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有MP: {sum(1 for r in rows if r.get('mp'))}"
    ws2["A4"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: teledynevisionsolutions.com modelselector (Area Scan)"
    ws2["A8"] = "含: Genie Nano / Falcon4 / LT Series；无芯片PN与分辨率宽高"
    ws2["A10"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G10"] = "产品线"
    for i, (k, v) in enumerate(
        Counter(r.get("product_line") for r in rows).most_common(15), 11
    ):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "dalsa_cameras.xlsx"
    out2 = DESKTOP / "DALSA_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "DALSA_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Teledyne DALSA area-scan from Model Finder")
    ap.add_argument("--timeout", type=int, default=120000)
    args = ap.parse_args()
    rows = scrape_model_finder(timeout_ms=args.timeout)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "dalsa_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] product_line", Counter(r.get("product_line") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} mp={sum(1 for r in clean if r.get('mp'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
