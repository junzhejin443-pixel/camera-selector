"""
Point Grey / 灰点 / Teledyne FLIR IIS area-scan adapter.

Scrapes Teledyne Vision Solutions Model Finder table and keeps
Point Grey heritage + FLIR IIS families (Blackfly/Grasshopper/Oryx/...).

Usage:
  python -m scrapers.brands.pointgrey.adapter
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
)
RAW_DIR = _ROOT / "storage" / "raw" / "pointgrey"
CLEAN_DIR = _ROOT / "storage" / "clean"

# Keep Point Grey / FLIR IIS product lines (exclude pure scientific Photometrics etc.)
KEEP_PRODUCT_RE = re.compile(
    r"Blackfly|Grasshopper|Oryx|Chameleon|Dragonfly|Firefly|Forge|"
    r"\bBFS-|\bBFLY-|\bGS3-|\bORX-|\bCM3-|\bFFY-|\bFLIR\b",
    re.I,
)
MODEL_RE = re.compile(
    r"\b((?:BFS|BFLY|GS3|ORX|CM3|FFY|BFLY)[A-Z0-9\-]+)\b",
    re.I,
)


def series_from_model(model: str, product_line: str) -> str:
    m = (model or "").upper()
    pl = product_line or ""
    if "Blackfly S" in pl or m.startswith("BFS-"):
        return "Blackfly S"
    if "Blackfly" in pl or m.startswith("BFLY-"):
        return "Blackfly"
    if "Grasshopper" in pl or m.startswith("GS3-"):
        return "Grasshopper3"
    if "Oryx" in pl or m.startswith("ORX-"):
        return "Oryx"
    if "Chameleon" in pl or m.startswith("CM3-"):
        return "Chameleon3"
    if "Dragonfly" in pl:
        return "Dragonfly S"
    if "Firefly" in pl or m.startswith("FFY-"):
        return "Firefly S"
    if "Forge" in pl:
        return "Forge"
    return pl.split("\n")[0].strip() or "FLIR IIS"


def color_from_spectrum_or_model(spectrum: str | None, model: str) -> tuple[str | None, str | None]:
    sp = (spectrum or "").strip().lower()
    if "mono" in sp:
        return "Mono", "黑白"
    if "color" in sp or "colour" in sp:
        return "Color", "彩色"
    if "nir" in sp:
        return "NIR", "近红外"
    if "polar" in sp:
        return "Polarized", "偏振"
    m = (model or "").upper()
    # BFS-U3-51S5M-C  /  ...C-C
    if re.search(r"M(?:-C|-CS|-BD2)?$", m) or re.search(r"M-BD", m):
        return "Mono", "黑白"
    if re.search(r"C(?:-C|-CS|-BD2)?$", m) or re.search(r"C-BD", m):
        # careful: last letter group
        if re.search(r"[0-9]S\d+[A-Z]*C(?:-|$)", m) or re.search(r"C-C$|C-CS$|C-BD", m):
            return "Color", "彩色"
    if "M-" in m.split("-")[-1] or m.endswith("M"):
        return "Mono", "黑白"
    if m.endswith("C") or "C-" in "-".join(m.split("-")[-2:]):
        return "Color", "彩色"
    return None, None


def interface_from_model(model: str, iface: str | None) -> str | None:
    if iface:
        return normalize_interface(iface) or iface
    m = (model or "").upper()
    if "-U3-" in m or m.startswith("BFS-U3"):
        return "USB3"
    if "-PGE-" in m or "-GE-" in m or "PGE" in m:
        return "GigE"
    if "5G" in m or "G5" in m:
        return "5GigE"
    return None


def parse_product_cell(text: str) -> tuple[str, str]:
    """'Blackfly S USB3\\nBFS-U3-51S5M-C' -> (line, model)"""
    parts = [p.strip() for p in (text or "").split("\n") if p.strip()]
    if not parts:
        return "", ""
    if len(parts) == 1:
        m = MODEL_RE.search(parts[0])
        return parts[0], (m.group(1) if m else parts[0])
    # last token that looks like model
    model = ""
    for p in reversed(parts):
        m = MODEL_RE.search(p)
        if m:
            model = m.group(1)
            break
        if re.match(r"^[A-Z0-9\-]{6,}$", p):
            model = p
            break
    line = parts[0]
    if not model:
        model = parts[-1]
    return line, model


def scrape_model_finder(timeout_ms: int = 90000) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )
        print("[nav]", MODEL_FINDER, flush=True)
        page.goto(MODEL_FINDER, wait_until="domcontentloaded", timeout=timeout_ms)
        time.sleep(5)
        # load more by scrolling
        for _ in range(25):
            page.mouse.wheel(0, 3000)
            time.sleep(0.25)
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

        # also collect model links for url
        links = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        model_urls: dict[str, str] = {}
        for href in links:
            m = re.search(r"model=([A-Za-z0-9\-]+)", href)
            if m:
                model_urls[m.group(1).upper()] = href.split("#")[0]
        browser.close()

    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    header = None
    for cells in raw_rows:
        joined = " ".join(cells).lower()
        if "product" in joined and "fps" in joined and header is None:
            header = [c.lower() for c in cells]
            continue
        if header is None:
            # fallback fixed order from known header
            if len(cells) >= 6 and MODEL_RE.search(cells[0] + " " + (cells[1] if len(cells) > 1 else "")):
                pass
            else:
                continue

        # fixed layout from probe: Product, MP, FPS, Pixel Size, Interface, Spectrum, Price...
        product_text = cells[0] if cells else ""
        if not KEEP_PRODUCT_RE.search(product_text):
            continue
        line, model = parse_product_cell(product_text)
        if not model or len(model) < 5:
            continue

        mp = None
        fps = None
        pixel = None
        iface = None
        spectrum = None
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
        series = series_from_model(model, line)
        url = model_urls.get(model.upper())
        if not url:
            # construct family product page guess
            if model.upper().startswith("BFS-"):
                if "BD2" in model.upper():
                    url = f"https://www.teledynevisionsolutions.com/products/blackfly-s-board-level/?model={model}"
                elif "U3" in model.upper():
                    url = f"https://www.teledynevisionsolutions.com/products/blackfly-s-usb3/?model={model}"
                else:
                    url = f"https://www.teledynevisionsolutions.com/products/blackfly-s-gige/?model={model}"

        # res from MP alone not enough — leave null unless we can decode from name
        # Blackfly codes like 51S5 ~ 5.0MP 2448x2048 not reliable; keep mp
        rows.append(
            {
                "model": model,
                "brand": "灰点/FLIR",
                "series": series,
                "product_line": line,
                "sensor": None,
                "chip_vendor_guess": None,
                "res_w": None,
                "res_h": None,
                "res_text": None,
                "pixel_um": pixel,
                "optical_format": None,
                "shutter": None,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": interface_from_model(model, iface),
                "lens_mount": "Board" if "Board" in line or "BD" in model.upper() else "C-mount",
                "url": url,
                "source": "teledynevisionsolutions.com/modelselector",
                "status": "model_finder",
                "scraped_at": scraped_at,
                "remark": "灰点=Point Grey，现 Teledyne FLIR IIS",
            }
        )
    return rows


def enrich_from_sensor_lib(rows: list[dict[str, Any]]) -> None:
    """Optional: no sensor name in table; skip heavy detail for V1."""
    pass


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    deduped = []
    for r in rows:
        m = r.get("model")
        if not m or m.upper() in seen:
            continue
        seen.add(m.upper())
        deduped.append(r)
    rows = deduped

    jpath = CLEAN_DIR / "pointgrey_cameras.json"
    cpath = CLEAN_DIR / "pointgrey_cameras.csv"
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
    print(f"[out] {jpath} ({len(rows)})")
    print(f"[out] {cpath}")

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        # only chips with sensor filled
        write_chips(build_index([r for r in rows if r.get("sensor")]), prefix="pointgrey_sensors")
    except Exception as e:
        print("[chip]", e)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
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
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "灰点FLIR面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="5B2C6F")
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
    ws.column_dimensions["A"].width = 26

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "灰点 Point Grey / Teledyne FLIR IIS 面阵相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有MP: {sum(1 for r in rows if r.get('mp'))}"
    ws2["A4"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = "说明: 来自 Teledyne Model Finder；分辨率宽高官网表未直接给出，已有 MP/像元/接口/黑白彩色"
    ws2["A8"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 9):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "pointgrey_cameras.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "灰点_FLIR_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}")
    except PermissionError:
        alt = Path(r"C:\Users\22082\Desktop") / "灰点_FLIR_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}")
    print(f"[out] {out1}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeout", type=int, default=90000)
    args = ap.parse_args()
    rows = scrape_model_finder(timeout_ms=args.timeout)
    write_outputs(rows)
    print("[summary] series", Counter(r.get("series") for r in rows).most_common())
    print("[summary] color", Counter(r.get("color") for r in rows))
    print(
        f"[summary] n={len(rows)} mp={sum(1 for r in rows if r.get('mp'))} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"fps={sum(1 for r in rows if r.get('fps'))}"
    )


if __name__ == "__main__":
    main()
