"""
深视智能 SinceVision (SSZN) high-speed / sCMOS camera adapter.

Source: https://www.cnsszn.com scientific-imaging series pages + comparison tables.

Usage:
  python -m scrapers.brands.sszn.adapter
  python -m scrapers.brands.sszn.adapter --from-cache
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

from scrapers.lib.normalize import parse_fps, parse_pixel_um, parse_resolution_hv  # noqa: E402

BASE = "https://www.cnsszn.com"

SERIES_PAGES = [
    {
        "id": "ultra-high-speed",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/ultra-high-speed-series",
        "series": "超高速",
        "family": "高速相机",
    },
    {
        "id": "high-speed-hd",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/high-speed-hd-series",
        "series": "高速高清",
        "family": "高速相机",
    },
    {
        "id": "ultra-hd",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/ultra-hd-series",
        "series": "超高清",
        "family": "高速相机",
    },
    {
        "id": "mini",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/mini-series",
        "series": "MINI",
        "family": "高速相机",
    },
    {
        "id": "sh2",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/sh2-series",
        "series": "精灵SH2",
        "family": "高速相机",
    },
    {
        "id": "shs",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/shs-series",
        "series": "实时传输SHS",
        "family": "高速相机",
    },
    {
        "id": "air",
        "url": f"{BASE}/scientific-imaging/high-speed-camera/air-series",
        "series": "AIR",
        "family": "高速相机",
    },
    {
        "id": "hub-hs",
        "url": f"{BASE}/scientific-imaging/high-speed-camera",
        "series": "高速相机",
        "family": "高速相机",
    },
    {
        "id": "solis",
        "url": f"{BASE}/scientific-imaging/scoms-camera/solis-series-products",
        "series": "Solis",
        "family": "sCMOS",
    },
    {
        "id": "scmos-hub",
        "url": f"{BASE}/scientific-imaging/scoms-camera",
        "series": "Solis",
        "family": "sCMOS",
    },
]

RAW_DIR = _ROOT / "storage" / "raw" / "sszn"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)

MODEL_RE = re.compile(
    r"\b((?:SH\d|SHS|AIR|Solis\s*B?\d*)[A-Z0-9\-]*(?:\s*PRO)?|"
    r"Solis\s+B\d+\s*PRO?|"
    r"SH\d-\d+[A-Z0-9\-]*|AIR-\d+|SHS-\d+|Solis\s+B\d+)\b",
    re.I,
)


def http_get(url: str, tries: int = 4) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.7 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def normalize_model(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    s = s.replace("×", "x")
    # Solis B0555 PRO
    m = re.search(r"(Solis\s+B\d+(?:\s*PRO)?)", s, re.I)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    # SH8-130 Max before plain SH8-130
    m = re.search(r"\b(SH\d-\d+\s*Max)\b", s, re.I)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).title().replace("Sh", "SH").replace("Max", "Max")
    m = re.search(r"\b(SH\d-\d+[A-Z0-9\-]*|SHS-\d+|AIR-\d+)\b", s, re.I)
    if m:
        return m.group(1).upper()
    return s


def parse_res_text(s: str) -> tuple[int | None, int | None, str | None]:
    s = s.replace("×", "x").replace("X", "x").replace("*", "x")
    m = re.search(r"(\d{3,5})\s*x\s*(\d{3,5})", s)
    if m:
        return int(m.group(1)), int(m.group(2)), f"{m.group(1)}x{m.group(2)}"
    return parse_resolution_hv(s)


def parse_fps_text(s: str) -> tuple[float | None, str | None]:
    if not s:
        return None, None
    # 30000FPS / 1000FPS / 240FPS@全局
    nums = re.findall(r"([\d.]+)\s*FPS", s, re.I)
    vals = []
    for n in nums:
        try:
            vals.append(float(n))
        except ValueError:
            pass
    if vals:
        # full-frame is usually first; keep max for peak
        return max(vals), s[:120]
    return parse_fps(s), s[:120]


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw)
    low = s.lower().replace(" ", "")
    parts = []
    if "10gige" in low or "10gig" in low:
        parts.append("10GigE")
    elif "gige" in low:
        parts.append("GigE")
    if "cxp" in low or "coax" in low:
        parts.append("CXP")
    if "usb3" in low or "usb 3" in s.lower() or "usb3.1" in low:
        parts.append("USB3")
    elif re.search(r"\busb\b", s, re.I):
        parts.append("USB")
    if parts:
        return "/".join(dict.fromkeys(parts))
    # reject non-interface garbage (e.g. leftover card text)
    if re.search(r"fps|分辨率|像元|相机", s, re.I) or len(s) > 30:
        return None
    return s[:40]


def series_from_model(model: str, series_hint: str) -> str:
    m = (model or "").upper()
    if m.startswith("SOLIS"):
        return "Solis"
    if m.startswith("SHS"):
        return "SHS"
    if m.startswith("AIR"):
        return "AIR"
    if m.startswith("SH8"):
        return "SH8"
    if m.startswith("SH6"):
        return "SH6"
    if m.startswith("SH3") or m.startswith("SH2"):
        return m[:3]
    return series_hint or "深视"


def parse_card_link(text: str, href: str, meta: dict[str, str]) -> dict[str, Any] | None:
    """Parse 'SH6-109 1280×1024@9500FPS大容量超高速摄像机'."""
    model = normalize_model(text)
    if not re.search(r"SH|AIR|Solis", model, re.I):
        return None
    # avoid category only
    if model in {"高速相机", "sCMOS相机", "Solis系列"}:
        return None

    res_w = res_h = res_text = None
    fps = fps_text = None
    # 1280×1024@9500FPS
    m = re.search(
        r"(\d{3,5})\s*[x×\*]\s*(\d{3,5})\s*@\s*([\d.]+)\s*FPS",
        text,
        re.I,
    )
    if m:
        res_w, res_h = int(m.group(1)), int(m.group(2))
        res_text = f"{res_w}x{res_h}"
        fps = float(m.group(3))
        fps_text = f"{m.group(3)}FPS"
    else:
        res_w, res_h, res_text = parse_res_text(text)
        fps, fps_text = parse_fps_text(text)

    url = urljoin(BASE + "/", href)
    return {
        "model": model,
        "_card": text[:200],
        "_url": url,
        "_series_hint": meta.get("series") or "",
        "_family": meta.get("family") or "",
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "fps": fps,
        "fps_text": fps_text,
    }


def parse_comparison_table(soup: BeautifulSoup, meta: dict[str, str], page_url: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows_raw = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows_raw.append(cells)
        if len(rows_raw) < 2:
            continue
        headers = [re.sub(r"\s+", "", h) for h in rows_raw[0]]
        hblob = "".join(headers)
        if "型号" not in hblob and "型号" not in "".join(rows_raw[0]):
            continue
        # map header indices
        def idx(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(rows_raw[0]):
                    if n in h.replace(" ", ""):
                        return i
            return None

        i_model = idx("型号")
        if i_model is None:
            continue
        i_res = idx("满画幅分辨率", "最大分辨率", "分辨率")
        i_fps = idx("满幅拍摄速度", "满幅")
        i_maxfps = idx("最大拍摄速度", "最大拍摄")
        i_pixel = idx("像元尺寸", "像元")
        i_iface = idx("数据接口", "接口")
        i_qe = idx("量子效率")
        i_noise = idx("读出噪声")
        i_dark = idx("暗电流")
        i_exp = idx("最小曝光")

        for cells in rows_raw[1:]:
            if len(cells) <= i_model:
                continue
            model = normalize_model(cells[i_model])
            if not re.search(r"SH|AIR|Solis", model, re.I):
                continue

            def cell(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                return cells[i].strip() or None

            res_w, res_h, res_text = parse_res_text(cell(i_res) or "")
            fps, fps_text = parse_fps_text(cell(i_fps) or "")
            max_fps, max_fps_text = parse_fps_text(cell(i_maxfps) or "")
            # prefer full-frame as fps, store max separately
            pixel = parse_pixel_um(cell(i_pixel))
            iface = map_interface(cell(i_iface))

            out.append(
                {
                    "model": model,
                    "_card": " | ".join(cells[:8]),
                    "_url": page_url,
                    "_series_hint": meta.get("series") or "",
                    "_family": meta.get("family") or "",
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "fps": fps,
                    "fps_text": fps_text,
                    "max_fps": max_fps,
                    "max_fps_text": max_fps_text,
                    "pixel_um": pixel,
                    "interface": iface,
                    "qe": cell(i_qe),
                    "read_noise": cell(i_noise),
                    "dark_current": cell(i_dark),
                    "min_exposure": cell(i_exp),
                    "_from_table": True,
                }
            )
    return out


def map_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    model = (rec.get("model") or "").strip()
    if not model:
        return None
    # clean model
    model = re.sub(r"\s+", " ", model)
    if model.upper().endswith(" MAX"):
        model = model  # keep
    family = rec.get("_family") or "高速相机"
    series = series_from_model(model, rec.get("_series_hint") or "")

    res_w = rec.get("res_w")
    res_h = rec.get("res_h")
    res_text = rec.get("res_text")
    fps = rec.get("fps")
    fps_text = rec.get("fps_text")
    if rec.get("max_fps") and (fps is None or rec["max_fps"] > (fps or 0)):
        # keep full-frame as primary fps; remark peak
        pass

    category = "高速相机" if family == "高速相机" else "sCMOS科学相机"
    if series == "Solis":
        category = "sCMOS科学相机"

    iface = rec.get("interface")
    # parse interface from fps text e.g. 100FPS@10Gige，40FPS@USB
    if not iface:
        iface = map_interface(f"{rec.get('fps_text') or ''} {rec.get('_card') or ''}")
    # SHS is CXP
    if not iface and series == "SHS":
        iface = "CXP"
    if not iface and family == "高速相机":
        iface = "10GigE/GigE"

    color, color_zh = "Mono", "黑白"
    if series == "Solis":
        color, color_zh = "Mono", "黑白"

    mp = None
    if res_w and res_h:
        mp = round(int(res_w) * int(res_h) / 1e6, 3)

    remark_parts = []
    if rec.get("max_fps"):
        remark_parts.append(f"峰值帧率={rec.get('max_fps_text') or rec.get('max_fps')}")
    if rec.get("min_exposure"):
        remark_parts.append(f"最小曝光={rec['min_exposure']}")
    if rec.get("read_noise"):
        remark_parts.append(f"读出噪声={rec['read_noise']}")

    return {
        "model": model,
        "brand": "深视智能",
        "brand_en": "SinceVision",
        "series": series,
        "category": category,
        "product_name": rec.get("_card") or model,
        "family": family,
        "sensor": None,
        "sensor_raw": None,
        "chip_vendor_guess": None,
        "res_w": int(res_w) if res_w else None,
        "res_h": int(res_h) if res_h else None,
        "res_text": res_text,
        "pixel_um": rec.get("pixel_um"),
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": fps,
        "fps_text": fps_text,
        "max_fps": rec.get("max_fps"),
        "interface": iface,
        "lens_mount": "C-mount" if family == "高速相机" else None,
        "qe": rec.get("qe"),
        "read_noise": rec.get("read_noise"),
        "dark_current": rec.get("dark_current"),
        "url": rec.get("_url"),
        "docs_url": None,
        "source": rec.get("_url") or "cnsszn.com",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remark_parts) if remark_parts else None,
    }


def discover_and_fetch() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    by_model: dict[str, dict[str, Any]] = {}

    for sp in SERIES_PAGES:
        print(f"[series] {sp['id']} {sp['url']}", flush=True)
        try:
            r = http_get(sp["url"])
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        (RAW_DIR / f"series_{sp['id']}.html").write_text(
            r.text[:800000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        meta = {"series": sp["series"], "family": sp["family"]}

        # table first (richer)
        for rec in parse_comparison_table(soup, meta, sp["url"]):
            key = rec["model"].upper().replace(" ", "")
            prev = by_model.get(key)
            if not prev or rec.get("_from_table"):
                if prev:
                    for k, v in prev.items():
                        if rec.get(k) in (None, "") and v not in (None, ""):
                            rec[k] = v
                by_model[key] = rec

        # product links
        n = 0
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text = a.get_text(" ", strip=True)
            if not re.search(r"scientific-imaging/(high-speed|scoms)", href):
                continue
            if not re.search(r"/\d+$", href.rstrip("/")):
                continue  # need product id
            rec = parse_card_link(text, href, meta)
            if not rec:
                continue
            key = rec["model"].upper().replace(" ", "")
            if key not in by_model:
                by_model[key] = rec
                n += 1
            else:
                prev = by_model[key]
                # fill missing + better url
                if "/scientific-imaging/" in href and re.search(r"/\d+$", href.rstrip("/")):
                    prev["_url"] = urljoin(BASE + "/", href)
                for k, v in rec.items():
                    if prev.get(k) in (None, "") and v not in (None, ""):
                        prev[k] = v
        print(f"  cards+table total keys={len(by_model)} (+list {n})", flush=True)
        time.sleep(0.3)

    rows = []
    for rec in by_model.values():
        row = map_row(rec, scraped_at)
        if row:
            rows.append(row)

    (RAW_DIR / "all_products.json").write_text(
        json.dumps(list(by_model.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[fetch] rows={len(rows)}", flush=True)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    path = RAW_DIR / "all_products.json"
    if not path.exists():
        raise FileNotFoundError("all_products.json missing")
    products = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for rec in products:
        row = map_row(rec, scraped_at)
        if row:
            rows.append(row)
    print(f"[cache] {len(products)} → {len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "fps", "pixel_um", "interface", "max_fps", "url")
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
        key=lambda x: (x.get("family") or "", x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "sszn_cameras.json"
    cpath = CLEAN_DIR / "sszn_cameras.csv"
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
        ("series", "系列"),
        ("family", "产品族"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直分辨率"),
        ("res_text", "分辨率"),
        ("mp", "百万像素"),
        ("pixel_um", "像元_um"),
        ("fps", "满幅帧率"),
        ("fps_text", "帧率原文"),
        ("max_fps", "峰值帧率"),
        ("interface", "接口"),
        ("color", "颜色"),
        ("qe", "量子效率"),
        ("read_noise", "读出噪声"),
        ("dark_current", "暗电流"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "深视智能相机"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="0E6655")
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
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["F"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "深视智能 SinceVision / SSZN — 高速相机 + Solis sCMOS"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A5"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: cnsszn.com scientific-imaging"
    ws2["A8"] = "说明: 不含工业点激光/轮廓传感器；仅高速与 sCMOS 相机"
    ws2["A10"] = "系列"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "产品族"
    for i, (k, v) in enumerate(Counter(r.get("family") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "sszn_cameras.xlsx"
    out2 = DESKTOP / "深视智能_相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "深视智能_相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="深视智能 SSZN camera adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = discover_and_fetch()
    write_outputs(rows)

    clean = json.loads((CLEAN_DIR / "sszn_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] family", Counter(r.get("family") for r in clean).most_common())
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
            f"fps={s.get('fps')} iface={s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
