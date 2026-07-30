"""
汇川视觉 (Inovance Vision) line-scan adapter.

Source: http://www.inovance-iv.cn/products_list/16.html
Models: ICX* (华睿 OEM), HC-CAM* (和谦 OEM)

Does NOT overwrite area-scan inovance_cameras.*.

Usage:
  python -m scrapers.brands.inovance.adapter_linescan
  python -m scrapers.brands.inovance.adapter_linescan --from-cache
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
from xml.sax.saxutils import escape

import requests
import urllib3
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.inovance.adapter import (  # noqa: E402
    map_color,
    map_interface,
)

BASE = "http://www.inovance-iv.cn"
LIST_URL = f"{BASE}/products_list/16.html"
RAW_DIR = _ROOT / "storage" / "raw" / "inovance"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.verify = False
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

# Spec hints from model codes + channel OEM tables (site detail often sparse)
FALLBACK: dict[str, dict[str, Any]] = {
    "ICX081KM": {
        "res_w": 8192,
        "interface": "Camera Link",
        "color": "Mono",
        "color_zh": "黑白",
        "oem": "华睿",
        "hint": "8K CL mono; iRayple OEM",
    },
    "ICX081GM": {
        "res_w": 8192,
        "interface": "GigE",
        "color": "Mono",
        "color_zh": "黑白",
        "oem": "华睿",
        "hint": "8K GigE mono; iRayple OEM",
    },
    "ICX042GM": {
        "res_w": 4096,
        "interface": "GigE",
        "color": "Mono",
        "color_zh": "黑白",
        "oem": "华睿",
        "hint": "4K GigE mono; iRayple OEM",
    },
    "ICX042GC": {
        "res_w": 4096,
        "interface": "GigE",
        "color": "Color",
        "color_zh": "彩色",
        "oem": "华睿",
        "hint": "4K GigE color; iRayple OEM",
    },
    "HC-CAM-14-XB-16S": {
        "res_w": 16384,
        "interface": None,
        "color": "Mono",
        "color_zh": "黑白",
        "oem": "和谦",
        "hint": "16K line; 和谦 OEM",
    },
    "HC-CAM-14-XB-8S": {
        "res_w": 8192,
        "interface": None,
        "color": "Mono",
        "color_zh": "黑白",
        "oem": "和谦",
        "hint": "8K line; 和谦 OEM",
    },
}


def http_get(url: str, tries: int = 4) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=50, allow_redirects=True)
            if r.status_code == 200 and len(r.content) > 400:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.4 + i * 0.3)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("ICX"):
        return "ICX-线阵"
    if m.startswith("HC-CAM") or m.startswith("HC_CAM"):
        return "HC-CAM-线阵"
    return "线阵"


def res_from_model(model: str) -> int | None:
    m = (model or "").upper()
    # ICX081 -> 8K, ICX042 -> 4K
    mm = re.search(r"ICX0?(\d{2})", m)
    if mm:
        code = int(mm.group(1))
        # 81 -> 8K, 42 -> 4K, 21 -> 2K
        if code >= 80:
            return 8192
        if code >= 40:
            return 4096
        if code >= 20:
            return 2048
        return None
    if "16S" in m or re.search(r"[-_]16\b", m):
        return 16384
    if "8S" in m or re.search(r"[-_]8\b", m):
        return 8192
    return None


def parse_list_html(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[dict[str, Any]] = []
    for block in soup.select(".p_loopitem, .cus-loop-item"):
        attrs: dict[str, str] = {}
        for sp in block.select(".shuxing-item"):
            k = sp.get("data-key") or ""
            v = sp.get("data-value") or ""
            if k:
                attrs[k] = v
        model = attrs.get("型号") or ""
        if not model:
            t = block.select_one(".e_text-7, .s_title, p.e_text-7")
            if t:
                model = t.get_text(strip=True)
        if not model:
            continue
        ptype = attrs.get("类型") or ""
        if ptype and "线阵" not in ptype and not re.match(r"^(ICX|HC-CAM)", model, re.I):
            continue
        href = None
        a = block.select_one("a[href*='products_detail']")
        if a:
            href = a.get("href")
            if href and href.startswith("/"):
                href = BASE + href
        items.append(
            {
                "model": model.strip(),
                "oem_vendor": attrs.get("厂商"),
                "part_no": attrs.get("料号"),
                "url": href,
                "ptype": ptype or "线阵相机",
            }
        )
    # dedupe by model
    best: dict[str, dict[str, Any]] = {}
    for it in items:
        key = it["model"].upper()
        if key not in best or (it.get("url") and not best[key].get("url")):
            best[key] = it
    return list(best.values())


def enrich_detail(html: str, rec: dict[str, Any]) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    out = dict(rec)

    m = re.search(r"型号[：:]\s*([A-Za-z0-9\-_]+)", text)
    if m:
        out["model"] = m.group(1).strip()
    m = re.search(r"厂商[：:]\s*([^\n]+)", text)
    if m:
        out["oem_vendor"] = m.group(1).strip()

    # summary like 线阵相机-黑白-Gige-8K
    m = re.search(r"线阵相机[^\n]{3,100}", text)
    if m:
        out["summary"] = m.group(0).strip()
        blob = m.group(0)
        iface = map_interface(blob)
        if iface:
            out["interface"] = iface
        c, cz = map_color(blob, out.get("model"))
        if c:
            out["color"], out["color_zh"] = c, cz
        # 8K / 4K / 2K / 16K in summary
        if re.search(r"16\s*[Kk]|16384", blob):
            out["res_w"] = 16384
        elif re.search(r"8\s*[Kk]|8192", blob):
            out["res_w"] = 8192
        elif re.search(r"4\s*[Kk]|4096", blob):
            out["res_w"] = 4096
        elif re.search(r"2\s*[Kk]|2048", blob):
            out["res_w"] = 2048

    m_lr = re.search(r"([\d.]+)\s*[Kk][Hh][Zz]|行频[：:]\s*([\d.]+)", text)
    if m_lr:
        val = m_lr.group(1) or m_lr.group(2)
        try:
            out["line_rate_khz"] = float(val)
        except ValueError:
            pass

    m_pix = re.search(r"([\d.]+)\s*[µμu]m", text, re.I)
    if m_pix:
        try:
            out["pixel_um"] = float(m_pix.group(1))
        except ValueError:
            pass

    return out


def to_row(rec: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    model = rec.get("model") or ""
    fb = FALLBACK.get(model) or FALLBACK.get(model.upper()) or {}
    res_w = rec.get("res_w") or fb.get("res_w") or res_from_model(model)
    iface = map_interface(rec.get("interface") or fb.get("interface"))
    color = rec.get("color") or fb.get("color")
    color_zh = rec.get("color_zh") or fb.get("color_zh")
    if not color:
        color, color_zh = map_color(None, model)
    oem = rec.get("oem_vendor") or fb.get("oem")
    line_rate = rec.get("line_rate_khz")
    pixel = rec.get("pixel_um") or fb.get("pixel_um")

    remarks = []
    if oem:
        remarks.append(f"厂商={oem}")
    if rec.get("part_no"):
        remarks.append(f"料号={rec['part_no']}")
    if rec.get("summary"):
        remarks.append(rec["summary"][:80])
    if fb.get("hint"):
        remarks.append(fb["hint"])
    remarks.append("channel=汇川视觉")

    cat = "线阵"
    if res_w and res_w >= 12000:
        cat = "16K"
    elif res_w and res_w >= 6000:
        cat = "8K"
    elif res_w and res_w >= 3000:
        cat = "4K"
    elif res_w and res_w >= 1500:
        cat = "2K"

    return {
        "model": model,
        "brand": "汇川",
        "brand_en": "Inovance Vision",
        "series": series_from_model(model),
        "category": "线阵",
        "scan_type": "line-scan",
        "product_name": model,
        "family": cat,
        "sensor": None,
        "sensor_raw": None,
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": 1 if res_w else None,
        "res_text": f"{res_w} pixels" if res_w else None,
        "pixel_um": pixel,
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "fps_text": None,
        "max_fps": None,
        "line_rate_khz": line_rate,
        "line_rate_text": f"{line_rate}kHz" if line_rate else None,
        "interface": iface,
        "lens_mount": None,
        "oem_vendor": oem,
        "qe": None,
        "read_noise": None,
        "dark_current": None,
        "url": rec.get("url") or LIST_URL,
        "docs_url": None,
        "source": "inovance-iv.cn products_list/16 + details",
        "status": "online",
        "scraped_at": scraped_at,
        "remark": "; ".join(remarks),
    }


def discover(from_cache: bool = False) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    pages = RAW_DIR / "pages_linescan"
    pages.mkdir(parents=True, exist_ok=True)
    list_cache = RAW_DIR / "list_products_list_16.html"

    if from_cache and list_cache.exists():
        html = list_cache.read_text(encoding="utf-8", errors="replace")
        print("[cache] list 16", flush=True)
    else:
        r = http_get(LIST_URL)
        if not r and list_cache.exists():
            html = list_cache.read_text(encoding="utf-8", errors="replace")
            print("[warn] live list fail; using cache", flush=True)
        elif r:
            html = r.text
            list_cache.write_text(html, encoding="utf-8", errors="replace")
        else:
            # hard fallback catalog
            print("[warn] no list; FALLBACK only", flush=True)
            scraped_at = date.today().isoformat()
            return [
                to_row(
                    {
                        "model": m,
                        "url": LIST_URL,
                        "oem_vendor": fb.get("oem"),
                        "interface": fb.get("interface"),
                        "res_w": fb.get("res_w"),
                        "color": fb.get("color"),
                        "color_zh": fb.get("color_zh"),
                    },
                    scraped_at,
                )
                for m, fb in FALLBACK.items()
            ]

    items = parse_list_html(html)
    print(f"[list] {len(items)} line models", flush=True)
    if not items:
        # parse failed — use FALLBACK keys if present in html text
        for m in FALLBACK:
            if m in html:
                items.append({"model": m, "url": LIST_URL, "oem_vendor": FALLBACK[m].get("oem")})

    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for it in items:
        rec = dict(it)
        url = rec.get("url")
        if url and not from_cache:
            print(f"[detail] {rec.get('model')}", flush=True)
            r = http_get(url)
            if r:
                pid = re.search(r"products_detail/([^/.]+)", url)
                fname = f"{pid.group(1)}.html" if pid else f"{rec['model']}.html"
                (pages / fname).write_text(r.text[:500000], encoding="utf-8", errors="replace")
                rec = enrich_detail(r.text, rec)
            time.sleep(0.2)
        elif url and from_cache:
            pid = re.search(r"products_detail/([^/.]+)", url or "")
            if pid:
                p = pages / f"{pid.group(1)}.html"
                if p.exists():
                    rec = enrich_detail(
                        p.read_text(encoding="utf-8", errors="replace"), rec
                    )
        rows.append(to_row(rec, scraped_at))

    (RAW_DIR / "linescan_products.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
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
                for f in ("res_w", "line_rate_khz", "interface", "url", "oem_vendor")
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
    return sorted(best.values(), key=lambda x: (x.get("series") or "", x.get("model") or ""))


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("family", "分辨率档"),
        ("category", "分类"),
        ("oem_vendor", "OEM厂商"),
        ("res_w", "水平分辨率"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "线频_kHz"),
        ("line_rate_text", "线频原文"),
        ("interface", "接口"),
        ("color", "颜色"),
        ("url", "产品页"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    try:
        wb = Workbook()
        ws = wb.active
        ws.title = "汇川线阵"
        hf = Font(bold=True, color="FFFFFF")
        fill = PatternFill("solid", fgColor="1A5276")
        thin = Border(
            left=Side(style="thin", color="D9D9D9"),
            right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"),
            bottom=Side(style="thin", color="D9D9D9"),
        )
        for col, (_, name) in enumerate(cols, 1):
            cell = ws.cell(1, col, name)
            cell.font = hf
            cell.fill = fill
        for ri, row in enumerate(rows, 2):
            for ci, (key, _) in enumerate(cols, 1):
                cell = ws.cell(ri, ci, row.get(key))
                cell.border = thin
                cell.alignment = Alignment(wrap_text=True, vertical="center")
        for col in range(1, len(cols) + 1):
            letter = get_column_letter(col)
            maxlen = max(
                (len(str(ws.cell(r, col).value or "")) for r in range(1, len(rows) + 2)),
                default=8,
            )
            ws.column_dimensions[letter].width = min(max(maxlen + 2, 8), 48)
        if rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
        ws.freeze_panes = "A2"
        CLEAN_DIR.mkdir(parents=True, exist_ok=True)
        xpath = CLEAN_DIR / "inovance_linescan_cameras.xlsx"
        wb.save(xpath)
        print(f"[out] {xpath}", flush=True)
        try:
            DESKTOP.mkdir(parents=True, exist_ok=True)
            desk = DESKTOP / "汇川_线阵相机列表.xlsx"
            wb.save(desk)
            print(f"[out] {desk}", flush=True)
        except Exception as e:
            print(f"[warn] desktop: {e}", flush=True)
    except Exception as e:
        print(f"[warn] openpyxl: {e}; SpreadsheetML", flush=True)
        _ssml(rows, CLEAN_DIR / "inovance_linescan_cameras.xlsx", cols)
        try:
            _ssml(rows, DESKTOP / "汇川_线阵相机列表.xlsx", cols)
        except Exception as de:
            print(f"[warn] desktop ssml: {de}", flush=True)


def _ssml(rows: list[dict[str, Any]], path: Path, cols: list[tuple[str, str]]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?mso-application progid="Excel.Sheet"?>',
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"',
        ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
        '<Worksheet ss:Name="汇川线阵"><Table><Row>',
    ]
    for _, name in cols:
        lines.append(f'<Cell><Data ss:Type="String">{escape(name)}</Data></Cell>')
    lines.append("</Row>")
    for r in rows:
        lines.append("<Row>")
        for k, _ in cols:
            v = r.get(k)
            if v is None or v == "":
                lines.append("<Cell/>")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                lines.append(f'<Cell><Data ss:Type="Number">{v}</Data></Cell>')
            else:
                lines.append(f'<Cell><Data ss:Type="String">{escape(str(v))}</Data></Cell>')
        lines.append("</Row>")
    lines.append("</Table></Worksheet></Workbook>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[out ssml] {path}", flush=True)


def write_bundle(rows: list[dict[str, Any]]) -> None:
    rows = dedupe(rows)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    jpath = CLEAN_DIR / "inovance_linescan_cameras.json"
    cpath = CLEAN_DIR / "inovance_linescan_cameras.csv"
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
    print(f"[series] {dict(Counter(r.get('series') for r in rows))}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="汇川视觉 line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    args = ap.parse_args()
    rows = discover(from_cache=args.from_cache)
    write_bundle(rows)
    print(f"[done] linescan={len(rows)}", flush=True)


if __name__ == "__main__":
    main()
