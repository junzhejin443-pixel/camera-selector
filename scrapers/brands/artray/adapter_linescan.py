"""
ARTRAY Co., Ltd. LINE-SCAN / InGaAs SWIR line sensor adapter.

Source (EN + JP product tables):
  https://artray.co.jp/en/products/line-tnir.html
  https://artray.co.jp/en/products/l1024tnir.html
  https://artray.co.jp/products/line-tnir.html

Does NOT overwrite area-scan artray_cameras.*.

Usage:
  python -m scrapers.brands.artray.adapter_linescan
  python -m scrapers.brands.artray.adapter_linescan --from-cache
  python -m scrapers.brands.artray.adapter_linescan --curated-only
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from xml.sax.saxutils import escape

import requests
from bs4 import BeautifulSoup

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

BASE = "https://artray.co.jp"
PAGES = [
    f"{BASE}/en/products/line-tnir.html",
    f"{BASE}/en/products/l1024tnir.html",
]
RAW_DIR = _ROOT / "storage" / "raw" / "artray"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
    }
)

SOURCE = "artray.co.jp line-tnir / l1024tnir product tables"

XLSX_COLS = [
    ("model", "型号"),
    ("brand", "品牌"),
    ("brand_en", "品牌EN"),
    ("series", "系列"),
    ("category", "分类"),
    ("scan_type", "扫描类型"),
    ("product_name", "产品名称"),
    ("sensor", "传感器"),
    ("sensor_raw", "传感器原文"),
    ("chip_vendor_guess", "芯片厂家"),
    ("res_w", "水平像素"),
    ("res_h", "垂直/行数"),
    ("res_text", "分辨率"),
    ("pixel_um", "像元_um"),
    ("wavelength", "波段_nm"),
    ("color", "颜色"),
    ("color_zh", "彩色黑白"),
    ("line_rate_khz", "行频_kHz"),
    ("line_rate_text", "行频原文"),
    ("interface", "接口"),
    ("lens_mount", "镜头接口"),
    ("bit_depth", "位深"),
    ("url", "产品页"),
    ("docs_url", "说明书"),
    ("status", "数据状态"),
    ("source", "来源"),
    ("scraped_at", "抓取日期"),
    ("remark", "备注"),
]


# Official catalog (2026-07 product pages; 5 SKUs)
CURATED: list[dict[str, Any]] = [
    {
        "model": "ARTCAM-L256TNIR",
        "series": "LTNIR",
        "res_w": 256,
        "pixel_um": 50.0,
        "pixel_v_um": 50.0,
        "line_rate_hz": 14000,
        "wavelength": "950~1700",
        "sensor_mfr": "Hamamatsu Photonics",
        "sensor_raw": "InGaAs linear (Hamamatsu)",
        "lens_mount": "C",
        "interface": "USB3",
        "bit_depth": "14-bit",
        "image_size_mm": "12.8 × 0.05",
        "url": f"{BASE}/en/products/line-tnir.html",
        "docs_url": f"{BASE}/file/products/INSTRUCTION_EN_ARTCAM-LTNIR_V102.pdf",
        "remark": "C-mount family; max 14 kHz class",
    },
    {
        "model": "ARTCAM-L512TNIR",
        "series": "LTNIR",
        "res_w": 512,
        "pixel_um": 25.0,
        "pixel_v_um": 25.0,
        "line_rate_hz": 8150,
        "wavelength": "950~1700",
        "sensor_mfr": "Hamamatsu Photonics",
        "sensor_raw": "InGaAs linear (Hamamatsu)",
        "lens_mount": "C",
        "interface": "USB3",
        "bit_depth": "14-bit",
        "image_size_mm": "12.8 × 0.025",
        "url": f"{BASE}/en/products/line-tnir.html",
        "docs_url": f"{BASE}/file/products/INSTRUCTION_EN_ARTCAM-LTNIR_V102.pdf",
        "remark": "C-mount; EN table columns can misalign — use JP ラインレート",
    },
    {
        "model": "ARTCAM-L2048TNIR",
        "series": "LTNIR",
        "res_w": 2048,
        "pixel_um": 12.5,
        "pixel_v_um": 12.5,
        "line_rate_hz": 10000,
        "wavelength": "900~1700",
        "sensor_mfr": "Xenics",
        "sensor_raw": "InGaAs linear (Xenics)",
        "lens_mount": "C",
        "interface": "USB3",
        "bit_depth": "14-bit",
        "image_size_mm": "25.6 × 0.0125",
        "url": f"{BASE}/en/products/line-tnir.html",
        "docs_url": f"{BASE}/file/products/INSTRUCTION_EN_ARTCAM-L2048TNIR_V090.pdf",
        "remark": "Xenics InGaAs linear; ~10 kHz",
    },
    {
        "model": "ARTCAM-L1024DTNIR",
        "series": "L1024TNIR",
        "res_w": 1024,
        "pixel_um": 25.0,
        "pixel_v_um": 100.0,
        "line_rate_hz": 31446,
        "wavelength": "900~1700",
        "sensor_mfr": "Hamamatsu Photonics",
        "sensor_raw": "InGaAs linear (Hamamatsu)",
        "lens_mount": "F",
        "interface": "USB3",
        "bit_depth": "14-bit",
        "image_size_mm": "25.6 × 0.1",
        "url": f"{BASE}/en/products/l1024tnir.html",
        "docs_url": f"{BASE}/file/products/INSTRUCTION_EN_ARTCAM-L1024TNIR_V100.pdf",
        "remark": "High-speed L1024 family; tall pixel 25×100 μm; F-mount",
    },
    {
        "model": "ARTCAM-L1024DBTNIR",
        "series": "L1024TNIR",
        "res_w": 1024,
        "pixel_um": 25.0,
        "pixel_v_um": 25.0,
        "line_rate_hz": 31446,
        "wavelength": "900~1700",
        "sensor_mfr": "Hamamatsu Photonics",
        "sensor_raw": "InGaAs linear (Hamamatsu)",
        "lens_mount": "F",
        "interface": "USB3",
        "bit_depth": "14-bit",
        "image_size_mm": "25.6 × 0.025",
        "url": f"{BASE}/en/products/l1024tnir.html",
        "docs_url": f"{BASE}/file/products/INSTRUCTION_EN_ARTCAM-L1024TNIR_V100.pdf",
        "remark": "High-speed L1024 family; square 25×25 μm; F-mount",
    },
]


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
            time.sleep(0.5 + i * 0.3)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def category_from_res(res_w: int | None) -> str:
    if not res_w:
        return "SWIR-line"
    if res_w >= 2000:
        return "2K"
    if res_w >= 1000:
        return "1K"
    if res_w >= 500:
        return "0.5K"
    return "0.25K"


def make_row(spec: dict[str, Any], *, status: str, scraped_at: str) -> dict[str, Any]:
    res_w = int(spec["res_w"])
    rate_hz = spec.get("line_rate_hz")
    rate_khz = round(rate_hz / 1000.0, 3) if rate_hz else None
    rate_text = f"{rate_hz} Hz" if rate_hz else None
    mfr = spec.get("sensor_mfr") or ""
    vendor = None
    if "hamamatsu" in mfr.lower():
        vendor = "Hamamatsu"
    elif "xenics" in mfr.lower():
        vendor = "Xenics"
    return {
        "model": spec["model"],
        "brand": "Artray",
        "brand_en": "ARTRAY",
        "series": spec.get("series") or "LTNIR",
        "category": category_from_res(res_w),
        "scan_type": "line-scan",
        "product_name": f"ARTCAM-{spec.get('series', 'LTNIR')} InGaAs line scan",
        "sensor": "InGaAs",
        "sensor_raw": spec.get("sensor_raw") or mfr,
        "chip_vendor_guess": vendor,
        "res_w": res_w,
        "res_h": 1,
        "res_text": f"{res_w}x1",
        "pixel_um": spec.get("pixel_um"),
        "pixel_v_um": spec.get("pixel_v_um"),
        "wavelength": spec.get("wavelength"),
        "optical_format": None,
        "shutter": None,
        "color": "SWIR",
        "color_zh": "SWIR",
        "mp": None,
        "fps": None,
        "line_rate_khz": rate_khz,
        "line_rate_text": rate_text,
        "interface": spec.get("interface") or "USB3",
        "lens_mount": spec.get("lens_mount"),
        "bit_depth": spec.get("bit_depth"),
        "image_size_mm": spec.get("image_size_mm"),
        "url": spec.get("url"),
        "docs_url": spec.get("docs_url"),
        "status": status,
        "source": SOURCE,
        "scraped_at": scraped_at,
        "remark": spec.get("remark"),
    }


def curated_rows() -> list[dict[str, Any]]:
    today = date.today().isoformat()
    return [make_row(s, status="curated_official_table", scraped_at=today) for s in CURATED]


def norm_header(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").replace("\xa0", " ")).strip().lower()


def parse_tables(html: str, page_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = [norm_header(th.get_text(" ", strip=True)) for th in rows[0].find_all(["th", "td"])]
        if not any("model" in h or "型式" in h for h in headers):
            # JP headers
            if not any("型" in (h or "") for h in headers) and "model" not in " ".join(headers):
                if not any("artcam" in (c.get_text() or "").lower() for c in rows[1:]):
                    continue
        # build index
        idx: dict[str, int] = {}
        for i, h in enumerate(headers):
            if "model" in h or "型式" in h or "型" == h:
                idx.setdefault("model", i)
            elif "interface" in h or "フェース" in h or "インター" in h:
                idx.setdefault("interface", i)
            elif "pixel" in h and "size" in h or "画素サイズ" in h:
                idx.setdefault("pixel", i)
            elif ("pixels" in h or "画素数" in h) and "size" not in h:
                idx.setdefault("pixels", i)
            elif "sensor manufacturer" in h or "センサメーカー" in h or "メーカー" in h:
                idx.setdefault("mfr", i)
            elif "wavelength" in h or "検出波長" in h:
                idx.setdefault("wl", i)
            elif "frame rate" in h or "ラインレート" in h or "line rate" in h:
                idx.setdefault("rate", i)
            elif "a/d" in h or "分解能" in h:
                idx.setdefault("ad", i)
            elif "effective" in h or "有効" in h:
                idx.setdefault("img", i)

        for tr in rows[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            if not cells:
                continue
            # model from first cell / link
            model = None
            a = tr.find("a", href=True)
            docs = None
            if a:
                t = a.get_text(" ", strip=True)
                if re.search(r"ARTCAM-L", t, re.I):
                    model = t.strip()
                href = urljoin(page_url, a["href"])
                if href.lower().endswith(".pdf"):
                    docs = href
            if not model:
                blob = " ".join(cells)
                m = re.search(r"ARTCAM-L[\w\-]+", blob, re.I)
                if m:
                    model = m.group(0)
            if not model or not re.search(r"ARTCAM-L\d", model, re.I):
                continue

            def get(key: str) -> str | None:
                i = idx.get(key)
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip()
                return v or None

            pixels = get("pixels") or ""
            res_w = None
            mm = re.search(r"(\d{2,4})", pixels)
            if mm:
                res_w = int(mm.group(1))
            else:
                mm2 = re.search(r"ARTCAM-L(\d+)", model, re.I)
                if mm2:
                    res_w = int(mm2.group(1))

            px = get("pixel") or ""
            pixel_um = None
            mpx = re.search(r"([\d.]+)\s*[×x]\s*([\d.]+)", px)
            pixel_v = None
            if mpx:
                pixel_um = float(mpx.group(1))
                pixel_v = float(mpx.group(2))
            else:
                mpx2 = re.search(r"([\d.]+)", px)
                if mpx2:
                    pixel_um = float(mpx2.group(1))

            rate_raw = get("rate") or ""
            rate_hz = None
            mr = re.search(r"([\d,.\s]+)\s*(Hz|hz|kHz|KHz)?", rate_raw.replace(",", ""))
            if mr:
                try:
                    val = float(mr.group(1).replace(" ", ""))
                    unit = (mr.group(2) or "Hz").lower()
                    if unit == "khz":
                        rate_hz = int(val * 1000)
                    else:
                        rate_hz = int(val)
                except ValueError:
                    pass

            iface = get("interface") or "USB3.0"
            if "usb3" in iface.lower():
                iface = "USB3"
            wl = get("wl") or ""
            mfr = get("mfr") or ""
            series = "L1024TNIR" if "1024" in model.upper() else "LTNIR"
            mount = "F" if "1024" in model.upper() else "C"

            spec = {
                "model": model.upper().replace("ARTCAM-L", "ARTCAM-L") if model else model,
                "series": series,
                "res_w": res_w,
                "pixel_um": pixel_um,
                "pixel_v_um": pixel_v,
                "line_rate_hz": rate_hz,
                "wavelength": wl.replace(" ", "") if wl else None,
                "sensor_mfr": mfr,
                "sensor_raw": f"InGaAs linear ({mfr})" if mfr else "InGaAs linear",
                "lens_mount": mount,
                "interface": iface,
                "bit_depth": get("ad") or "14-bit",
                "image_size_mm": get("img"),
                "url": page_url,
                "docs_url": docs,
                "remark": None,
            }
            # normalize model casing
            spec["model"] = re.sub(r"\s+", "", model)
            if not spec["res_w"]:
                continue
            out.append(make_row(spec, status="online_table", scraped_at=today))
    return out


def fetch_live(from_cache: bool = False) -> tuple[list[dict[str, Any]], bool]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    live = False
    if from_cache:
        for p in sorted(RAW_DIR.glob("linescan_page_*.html")):
            rows.extend(parse_tables(p.read_text(encoding="utf-8", errors="replace"), BASE))
        if rows:
            return rows, True
    for i, url in enumerate(PAGES):
        r = http_get(url)
        if not r:
            continue
        live = True
        slug = url.rstrip("/").split("/")[-1].replace(".html", "")
        path = RAW_DIR / f"linescan_page_{slug}.html"
        path.write_text(r.text, encoding="utf-8", errors="replace")
        part = parse_tables(r.text, url)
        print(f"[page] {url} rows={len(part)}", flush=True)
        rows.extend(part)
        time.sleep(0.2)
    return rows, live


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
                for f in (
                    "res_w",
                    "line_rate_khz",
                    "pixel_um",
                    "wavelength",
                    "docs_url",
                    "chip_vendor_guess",
                )
                if x.get(f) not in (None, "")
            )

        prio = {"online_table": 2, "curated_official_table": 1}
        if prio.get(r.get("status") or "", 0) > prio.get(prev.get("status") or "", 0):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        elif score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return list(best.values())


def _col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell_xml(ref: str, value: Any) -> str:
    if value is None or value == "":
        return f'<c r="{ref}"/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'


def write_xlsx_stdlib(path: Path, rows: list[dict[str, Any]]) -> None:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    cells = [_cell_xml(f"{_col_letter(ci)}1", lab) for ci, (_, lab) in enumerate(XLSX_COLS, 1)]
    parts.append(f'<row r="1">{"".join(cells)}</row>')
    for ri, row in enumerate(rows, 2):
        cells = [
            _cell_xml(f"{_col_letter(ci)}{ri}", row.get(k)) for ci, (k, _) in enumerate(XLSX_COLS, 1)
        ]
        parts.append(f'<row r="{ri}">{"".join(cells)}</row>')
    parts.append("</sheetData></worksheet>")
    sheet_xml = "".join(parts)

    sum_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
        f'<row r="1">{_cell_xml("A1", "ARTRAY — InGaAs SWIR 线阵 (LTNIR / L1024TNIR)")}</row>',
        f'<row r="2">{_cell_xml("A2", f"机型数量: {len(rows)}")}</row>',
        f'<row r="3">{_cell_xml("A3", f"有行频: {sum(1 for r in rows if r.get("line_rate_khz") is not None)}")}</row>',
        f'<row r="4">{_cell_xml("A4", "来源: artray.co.jp/en/products/line-tnir.html + l1024tnir.html")}</row>',
        f'<row r="5">{_cell_xml("A5", "说明: 专用 InGaAs 线扫；非可见光工业线阵大户")}</row>',
        f'<row r="7">{_cell_xml("A7", "系列")}</row>',
    ]
    ri = 8
    for k, v in Counter(r.get("series") for r in rows).most_common():
        sum_parts.append(
            f'<row r="{ri}">{_cell_xml(f"A{ri}", k)}{_cell_xml(f"B{ri}", v)}</row>'
        )
        ri += 1
    ri += 1
    sum_parts.append(f'<row r="{ri}">{_cell_xml(f"A{ri}", "分辨率带")}</row>')
    ri += 1
    for k, v in Counter(r.get("category") for r in rows).most_common():
        sum_parts.append(
            f'<row r="{ri}">{_cell_xml(f"A{ri}", k)}{_cell_xml(f"B{ri}", v)}</row>'
        )
        ri += 1
    sum_parts.append("</sheetData></worksheet>")
    sum_xml = "".join(sum_parts)

    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>
"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>
"""
    wb = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="ARTRAY线阵" sheetId="1" r:id="rId1"/>
    <sheet name="汇总" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>
"""
    wb_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
</Relationships>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        z.writestr("xl/worksheets/sheet2.xml", sum_xml)
    print(f"[out] {path}", flush=True)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("res_w") or 0, r.get("model") or ""))
    jpath = CLEAN_DIR / "artray_linescan_cameras.json"
    cpath = CLEAN_DIR / "artray_linescan_cameras.csv"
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

    (RAW_DIR / "import_meta_linescan.json").write_text(
        json.dumps(
            {
                "brand": "Artray",
                "count": len(rows),
                "source": SOURCE,
                "scraped_at": rows[0]["scraped_at"] if rows else None,
                "models": [r["model"] for r in rows],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    x1 = CLEAN_DIR / "artray_linescan_cameras.xlsx"
    x2 = DESKTOP / "ARTRAY_线阵相机列表.xlsx"
    write_xlsx_stdlib(x1, rows)
    try:
        write_xlsx_stdlib(x2, rows)
    except OSError as e:
        alt = DESKTOP / "ARTRAY_线阵相机列表_新.xlsx"
        write_xlsx_stdlib(alt, rows)
        print(f"[warn] desktop save: {e} → {alt}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="ARTRAY InGaAs line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--curated-only", action="store_true")
    args = ap.parse_args()

    if args.curated_only:
        rows = curated_rows()
        live = False
    else:
        live_rows, live = fetch_live(from_cache=args.from_cache)
        rows = live_rows if live_rows else []
        # always merge curated for complete rates / mounts
        rows = dedupe(rows + curated_rows())
        if not live_rows:
            print("[info] live empty → curated-only fill", flush=True)

    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} live={live} "
        f"rate={sum(1 for r in rows if r.get('line_rate_khz') is not None)} "
        f"res={sum(1 for r in rows if r.get('res_w'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[cat]", Counter(r.get("category") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
