"""
Daheng Imaging (大恒图像) area-scan camera adapter.

Source: English site series tables
  https://en.daheng-imaging.com/index.php?m=content&c=index&a=lists&catid=2
  https://en.daheng-imaging.com/index.php?m=content&c=index&a=prolists&catid=...

Usage:
  python -m scrapers.brands.daheng.adapter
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

from scrapers.lib.normalize import (  # noqa: E402
    normalize_interface,
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://en.daheng-imaging.com"
CAMERAS_INDEX = f"{BASE}/index.php?m=content&c=index&a=lists&catid=2"

RAW_DIR = _ROOT / "storage" / "raw" / "daheng"
CLEAN_DIR = _ROOT / "storage" / "clean"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

# series name must match (case-insensitive) to be treated as camera family
CAMERA_SERIES_RE = re.compile(
    r"^(MER|ME2|MARS|VEN|MERCURY|VENUS)",
    re.I,
)

HEADER_ALIASES = {
    "model": {"model", "型号"},
    "resolution": {"resolution", "分辨率"},
    "fps": {"frame rate (fps)", "frame rate", "帧率", "max frame rate"},
    "sensor": {"sensor", "传感器"},
    "pixel": {"pixel size", "像元", "像元尺寸"},
    "interface": {"data interface", "interface", "数据接口"},
    "spectrum": {"spectrum", "color", "mono/color", "黑白/彩色", "色彩"},
}


def abs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return urljoin(BASE + "/", href.lstrip("/"))


def discover_series() -> list[tuple[str, str]]:
    r = SESSION.get(CAMERAS_INDEX, timeout=60)
    r.raise_for_status()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "cameras_index.html").write_text(r.text, encoding="utf-8", errors="ignore")
    pairs: dict[str, str] = {}
    for href, name in re.findall(
        r'href="([^"]*a=prolists[^"]*)"[^>]*>([^<]{1,100})',
        r.text,
        re.I,
    ):
        name = re.sub(r"\s+", " ", name).strip()
        if not CAMERA_SERIES_RE.search(name.replace(" ", "")):
            # also allow "xxx Series" with MER in name
            if not re.search(r"MER|ME2|MARS|VEN", name, re.I):
                continue
        url = abs_url(href)
        pairs[url] = name
    print(f"[discover] camera series: {len(pairs)}")
    for u, n in pairs.items():
        print(f"  {n} -> {u}")
    return [(n, u) for u, n in pairs.items()]


def normalize_header(h: str) -> str | None:
    key = re.sub(r"\s+", " ", (h or "").strip().lower())
    for canon, aliases in HEADER_ALIASES.items():
        if key in aliases or any(a in key for a in aliases):
            return canon
    return None


def parse_sensor_blob(text: str | None) -> dict[str, Any]:
    """Parse e.g. '1/1.8\" IMX993 Global shutter CMOS'."""
    out: dict[str, Any] = {
        "sensor": None,
        "optical_format": None,
        "shutter": None,
    }
    if not text:
        return out
    t = text.strip()
    # optical format at start
    m = re.match(
        r'^([\d./]+\s*"|[\d./]+\'\'|[\d./]+\s*inch|APS-C|APS-H|1"|2/3"|1/[\d.]+")\s*(.*)$',
        t,
        re.I,
    )
    rest = t
    if m:
        out["optical_format"] = m.group(1).replace("''", '"').strip()
        rest = m.group(2).strip()
    else:
        m2 = re.match(r"^([0-9./]+\"?)\s+(.*)$", t)
        if m2 and ("/" in m2.group(1) or m2.group(1).endswith('"')):
            out["optical_format"] = m2.group(1)
            rest = m2.group(2)

    low = rest.lower()
    if "global" in low:
        out["shutter"] = "Global"
    elif "rolling" in low:
        out["shutter"] = "Rolling"

    # sensor part number
    sm = re.search(
        r"\b(IMX\w+|PYTHON[\w-]*|AR0\w+|GMAX\w+|GSPRINT\w+|GSENSE\w+|CMV\w+|"
        r"SC\w+|XGS\w+|EV\w+|NOIP\w+|MT9\w+|KAI-?\w+|LUX\w+|HR|SS)\b",
        rest,
        re.I,
    )
    if sm:
        out["sensor"] = sm.group(1)
    else:
        # drop shutter words
        cleaned = re.sub(
            r"\b(global|rolling)\s*shutter\b|\bcmos\b|\bccd\b",
            "",
            rest,
            flags=re.I,
        ).strip(" ,;-")
        out["sensor"] = cleaned or None
    return out


def color_from_spectrum_or_model(spectrum: str | None, model: str) -> tuple[str | None, str | None]:
    sp = (spectrum or "").strip().lower()
    if "mono" in sp or "黑白" in (spectrum or ""):
        return "Mono", "黑白"
    if "color" in sp or "colour" in sp or "彩色" in (spectrum or ""):
        return "Color", "彩色"
    if "nir" in sp or "near" in sp:
        return "NIR", "近红外"
    if "swir" in sp:
        return "SWIR", "短波红外"
    # model suffix M/C
    m = (model or "").upper()
    # MER2-1220-9GM -> M, MER2-1220-9GC -> C
    if re.search(r"[UGX]\d*M(?:-|$|NIR|POL)", m) or re.search(r"(?<![A-Z])M(?:-NIR|-POL)?$", m):
        # careful: last letter before optional suffix
        pass
    if re.search(r"(U3|G|X2|G5|GT)?M(?:-|$)", m) and not re.search(r"C(?:-|$)", m.split("-")[-1] if "-" in m else m):
        # better: ending M or C
        tail = re.sub(r"(-NIR|-POL|-SWIR|-L|-P|-NF|/C|/M).*$", "", m)
        if tail.endswith("M"):
            return "Mono", "黑白"
        if tail.endswith("C"):
            return "Color", "彩色"
    if re.search(r"M(?:/C)?$", m) and "/C" in m:
        return None, None  # dual
    if m.rstrip().endswith("M") or re.search(r"M-NIR|M-POL|M-SWIR", m):
        return "Mono", "黑白"
    if m.rstrip().endswith("C") or re.search(r"C-NIR|C-POL", m):
        return "Color", "彩色"
    # MER2-xxx-9GM style
    if re.search(r"[0-9]G?M(?:-|$)", m):
        return "Mono", "黑白"
    if re.search(r"[0-9]G?C(?:-|$)", m):
        return "Color", "彩色"
    return None, None


def series_family(series_name: str, model: str) -> str:
    m = (model or "").upper()
    for pref in [
        "MER3",
        "MER2",
        "ME2S",
        "ME2P",
        "ME2C",
        "MARS",
        "VEN",
        "VE2S",
        "MER",
    ]:
        if m.startswith(pref):
            return pref
    # from series page title
    sn = series_name.upper()
    for pref in ["MER3", "MER2", "ME2S", "ME2P", "MARS", "VEN", "MER"]:
        if pref in sn.replace(" ", ""):
            return pref
    return series_name.split()[0] if series_name else "Daheng"


def parse_series_page(series_name: str, url: str, scraped_at: str) -> list[dict[str, Any]]:
    r = SESSION.get(url, timeout=90)
    r.raise_for_status()
    cat = re.search(r"catid=(\d+)", url)
    catid = cat.group(1) if cat else "x"
    (RAW_DIR / f"series_{catid}.html").write_text(
        r.text, encoding="utf-8", errors="ignore"
    )
    soup = BeautifulSoup(r.text, "html.parser")
    rows_out: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if len(trs) < 2:
            continue
        # find header row
        header_cells = [c.get_text(" ", strip=True) for c in trs[0].find_all(["th", "td"])]
        colmap: dict[int, str] = {}
        for i, h in enumerate(header_cells):
            canon = normalize_header(h)
            if canon:
                colmap[i] = canon
        if "model" not in colmap.values() or "resolution" not in colmap.values():
            continue

        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if len(cells) < 3:
                continue
            data = {colmap[i]: cells[i] for i in colmap if i < len(cells)}
            model = (data.get("model") or "").strip()
            if not model or not re.search(r"MER|ME2|MARS|VEN", model, re.I):
                # skip empty / feature rows
                continue
            if len(model) > 60:
                continue
            # skip if resolution looks wrong
            res_raw = data.get("resolution") or ""
            if not re.search(r"\d+\s*[x×*]\s*\d+", res_raw, re.I):
                continue

            res_w, res_h, res_text = parse_resolution_hv(res_raw.replace("×", "x").replace("*", "x"))
            sensor_info = parse_sensor_blob(data.get("sensor"))
            color, color_zh = color_from_spectrum_or_model(
                data.get("spectrum"), model
            )
            iface_raw = data.get("interface") or ""
            iface = normalize_interface(iface_raw.split(",")[0].strip()) or iface_raw

            # detail link if any
            detail_url = None
            a = tr.find("a", href=True)
            if a:
                detail_url = abs_url(a["href"])

            # lens default
            series = series_family(series_name, model)
            lens = "Board" if "VEN" in series.upper() or "BOARD" in series_name.upper() else "C-mount"

            rows_out.append(
                {
                    "model": model,
                    "brand": "大恒图像",
                    "series": series,
                    "series_page": series_name,
                    "sensor": sensor_info.get("sensor"),
                    "chip_vendor_guess": guess_sensor_vendor(sensor_info.get("sensor")),
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": parse_pixel_um(data.get("pixel")),
                    "optical_format": sensor_info.get("optical_format"),
                    "shutter": sensor_info.get("shutter"),
                    "color": color,
                    "color_zh": color_zh,
                    "mp": round(res_w * res_h / 1e6, 2) if res_w and res_h else None,
                    "fps": parse_fps(data.get("fps")),
                    "interface": iface,
                    "lens_mount": lens,
                    "url": detail_url or url,
                    "source": "en.daheng-imaging.com/prolists",
                    "status": "table",
                    "scraped_at": scraped_at,
                    "remark": None,
                }
            )
    return rows_out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for r in rows:
        m = r.get("model")
        if not m or m in seen:
            continue
        seen.add(m)
        deduped.append(r)
    rows = deduped

    jpath = CLEAN_DIR / "daheng_cameras.json"
    cpath = CLEAN_DIR / "daheng_cameras.csv"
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

        write_chips(build_index(rows), prefix="daheng_sensors")
    except Exception as e:
        print("[chip]", e)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("series_page", "系列页"),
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
    ws.title = "大恒面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="1F4E79")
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
    ws.column_dimensions["A"].width = 28

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "大恒图像 面阵工业相机（en.daheng-imaging.com）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A6"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A8"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 9):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "daheng_cameras.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "大恒_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}")
    except PermissionError:
        alt = Path(r"C:\Users\22082\Desktop") / "大恒_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}")
    print(f"[out] {out1}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sleep", type=float, default=0.4)
    ap.add_argument("--max-series", type=int, default=None)
    args = ap.parse_args()

    scraped_at = date.today().isoformat()
    series_list = discover_series()
    if args.max_series:
        series_list = series_list[: args.max_series]

    all_rows: list[dict[str, Any]] = []
    for i, (name, url) in enumerate(series_list, 1):
        print(f"[series] {i}/{len(series_list)} {name}")
        try:
            rows = parse_series_page(name, url, scraped_at)
            print(f"  +{len(rows)}")
            all_rows.extend(rows)
        except Exception as e:
            print(f"  ERR {e}")
        time.sleep(args.sleep)

    write_outputs(all_rows)
    print("[summary] series", Counter(r.get("series") for r in all_rows).most_common())
    print("[summary] color", Counter(r.get("color") for r in all_rows))
    print(
        f"[summary] n={len(all_rows)} res={sum(1 for r in all_rows if r.get('res_w'))} "
        f"sensor={sum(1 for r in all_rows if r.get('sensor'))} "
        f"shutter={sum(1 for r in all_rows if r.get('shutter'))} "
        f"color={sum(1 for r in all_rows if r.get('color'))}"
    )


if __name__ == "__main__":
    main()
