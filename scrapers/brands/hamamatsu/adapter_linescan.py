"""
Hamamatsu Photonics line-scan / TDI camera adapter.

Sources (EU EN site):
  - TDI cameras / board-level TDI
  - X-ray line scan / dual-energy / X-ray TDI series tables

Usage:
  python -m scrapers.brands.hamamatsu.adapter_linescan
  python -m scrapers.brands.hamamatsu.adapter_linescan --from-cache
  python -m scrapers.brands.hamamatsu.adapter_linescan --no-xray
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

BASE = "https://www.hamamatsu.com"
CATS = [
    {
        "id": "tdi",
        "url": f"{BASE}/eu/en/product/cameras/tdi-cameras.html",
        "family": "TDI",
        "scan_type": "TDI",
        "include_xray": False,
    },
    {
        "id": "board-tdi",
        "url": f"{BASE}/eu/en/product/cameras/board-level-tdi-cameras.html",
        "family": "Board-level TDI",
        "scan_type": "TDI",
        "include_xray": False,
    },
    {
        "id": "xray-line",
        "url": f"{BASE}/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras.html",
        "family": "X-ray line scan",
        "scan_type": "X-ray-line",
        "include_xray": True,
    },
    {
        "id": "xray-dual",
        "url": f"{BASE}/eu/en/product/cameras/x-ray-line-scan-cameras/dual-energy-x-ray-line-scan-cameras.html",
        "family": "X-ray dual-energy line",
        "scan_type": "X-ray-line",
        "include_xray": True,
    },
    {
        "id": "xray-tdi",
        "url": f"{BASE}/eu/en/product/cameras/x-ray-tdi-cameras.html",
        "family": "X-ray TDI",
        "scan_type": "X-ray-TDI",
        "include_xray": True,
    },
]

RAW_DIR = _ROOT / "storage" / "raw" / "hamamatsu"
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


def http_get(url: str, tries: int = 4) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=60)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(1 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def extract_cards(html: str, category: str) -> list[dict[str, Any]]:
    cards = []
    for m in re.finditer(
        r'"typeName":"(C[^"]+)".*?"detailUrl":"([^"]+)".*?"method":(\[.*?\])',
        html,
    ):
        model = m.group(1).strip()
        detail = m.group(2).strip()
        try:
            method = json.loads(m.group(3))
        except json.JSONDecodeError:
            method = []
        specs = {
            x.get("label"): x.get("value")
            for x in method
            if isinstance(x, dict) and x.get("label")
        }
        if not detail.startswith("http"):
            detail = urljoin(BASE + "/", detail.lstrip("/"))
            if not detail.startswith("http"):
                detail = "https://" + detail
        # normalize broken detail urls missing scheme host
        if detail.startswith("https://www.hamamatsu.com") is False:
            if "hamamatsu.com" in detail and not detail.startswith("http"):
                detail = "https://" + detail.lstrip("/")
        cards.append(
            {
                "category": category,
                "model_hint": model,
                "detailUrl": detail,
                "card_specs": specs,
            }
        )
    return cards


def parse_multi_column_table(table) -> list[dict[str, str]]:
    """Expand tables where first row is Type number with N variants."""
    rows_raw = []
    for tr in table.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if any(cells):
            rows_raw.append(cells)
    if not rows_raw:
        return []
    header = rows_raw[0]
    # Type number row with multiple models
    if re.search(r"type number|type no", header[0], re.I) and len(header) >= 2:
        models = [c for c in header[1:] if c and re.search(r"C\d{4}", c)]
        if not models and len(header) >= 2:
            # single model
            models = [header[1]] if header[1] else []
        if not models:
            return []
        n = len(models)
        out: list[dict[str, str]] = [{"Type number": m} for m in models]
        for row in rows_raw[1:]:
            if not row:
                continue
            # Hamamatsu X-ray line: orphan row with only "640 pixels | 1024 pixels | …"
            # (no "Number of pixels" label in first column)
            if all(re.search(r"^\d+\s*pixels?\s*$", (c or "").replace("\xa0", " ").strip(), re.I) for c in row if c):
                pix_cells = [c.replace("\xa0", " ").strip() for c in row if c]
                for i in range(n):
                    if i < len(pix_cells):
                        out[i]["Number of pixels"] = pix_cells[i]
                continue
            key = row[0] if row else ""
            if not key:
                continue
            vals = row[1:]
            if len(vals) == 0:
                continue
            if len(vals) == 1:
                # shared value
                for i in range(n):
                    out[i][key] = vals[0]
            else:
                for i in range(n):
                    if i < len(vals) and vals[i]:
                        out[i][key] = vals[i]
                    elif vals:
                        # ragged row: use last non-empty or first
                        out[i][key] = vals[min(i, len(vals) - 1)]
        return out

    # simple KV table
    kv: dict[str, str] = {}
    for row in rows_raw:
        if len(row) >= 2:
            kv[row[0]] = " | ".join(row[1:])
    return [kv] if kv else []


def parse_detail_page(html: str, url: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    blocks: list[dict[str, str]] = []
    for table in soup.find_all("table"):
        blocks.extend(parse_multi_column_table(table))
    # dedupe empty
    blocks = [b for b in blocks if b.get("Type number") or any(b.values())]
    if not blocks:
        # fallback single from title
        title = soup.title.get_text(strip=True) if soup.title else ""
        m = re.search(r"(C\d{5}(?:-[A-Za-z0-9]+)+)", title)
        if m:
            blocks = [{"Type number": m.group(1), "product_title": title}]
    for b in blocks:
        b["_url"] = url
        if soup.title:
            b["_page_title"] = soup.title.get_text(strip=True)
    return blocks


def pick(specs: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in specs.items():
            if pk.startswith("_"):
                continue
            if k.lower() == pk.lower() or k.lower() in pk.lower():
                return pv
    return None


def parse_pixels(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    s = (
        str(raw)
        .replace("（", "(")
        .replace("）", ")")
        .replace("×", "x")
        .replace("X", "x")
        .replace("*", "x")
        .replace("，", ",")
    )
    # 2048 (H)×128 (V)
    m = re.search(r"(\d+)\s*(?:\([Hh]\))?\s*x\s*(\d+)\s*(?:\([Vv]\))?", s)
    if m:
        return int(m.group(1)), int(m.group(2)), f"{m.group(1)}x{m.group(2)}"
    # "640 pixels" only
    m2 = re.search(r"(\d+)\s*pixels?", s, re.I)
    if m2:
        return int(m2.group(1)), 1, m2.group(1)
    return parse_resolution_hv(s)


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    # Max 50.0 kHz or 0.45 kHz to 50 kHz
    nums = re.findall(r"([\d.]+)\s*k\s*hz", s, re.I)
    vals = []
    for n in nums:
        try:
            vals.append(float(n))
        except ValueError:
            pass
    if vals:
        return max(vals), s
    # line speed only m/min without kHz
    return None, s


def parse_pixel_size(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("μ", "u").replace("µ", "u")
    m = re.search(r"([\d.]+)\s*um", s, re.I)
    if m:
        return float(m.group(1))
    # pitch 0.4 mm → 400 um
    m2 = re.search(r"([\d.]+)\s*mm", s, re.I)
    if m2 and ("pitch" in s.lower() or "element" in s.lower() or True):
        try:
            return float(m2.group(1)) * 1000.0
        except ValueError:
            pass
    return parse_pixel_um(raw)


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    low = s.lower().replace(" ", "")
    if "cameralink" in low or "camera link" in s.lower():
        return "CL"
    if "usb3" in low or "usb 3" in s.lower():
        return "USB3"
    if "gige" in low:
        return "GigE"
    if "cxp" in low or "coax" in low:
        return "CXP"
    return s[:40]


def series_from_model(model: str, family: str) -> str:
    m = (model or "").upper()
    if m.startswith("C10000"):
        return "C10000 TDI"
    if m.startswith("C14300"):
        return "C14300"
    if m.startswith("C14960"):
        return "C14960"
    if m.startswith("C11800"):
        return "C11800"
    if m.startswith("C17300"):
        return "C17300"
    if m.startswith("C12300"):
        return "C12300"
    pref = re.match(r"(C\d{5})", m)
    return pref.group(1) if pref else (family or "Hamamatsu")


def map_block(
    specs: dict[str, str],
    *,
    family: str,
    scan_type: str,
    scraped_at: str,
    source: str,
) -> dict[str, Any] | None:
    model = (
        pick(specs, "Type number", "typeName")
        or specs.get("Type number")
        or ""
    )
    # multi joined models shouldn't reach here
    if "|" in model:
        model = model.split("|")[0].strip()
    model = model.strip()
    if not model or not re.search(r"C\d{4}", model):
        return None
    if "series" in model.lower() and not re.search(r"C\d{5}-", model):
        return None

    # pixels
    pix_raw = (
        pick(
            specs,
            "Effective number of pixels",
            "Number of pixels",
            "Pixel number",
            "labelEffectivePixels",
        )
        or ""
    )
    # series tables sometimes put "640 pixels" as a key with empty structure
    if not pix_raw:
        for k, v in specs.items():
            if re.search(r"^\d+\s*pixels?", k, re.I):
                # multi-col was wrong-keyed; value may be other counts
                pix_raw = k
                break
            if re.search(r"pixel number|number of pixels|effective number", k, re.I):
                pix_raw = v
                break

    res_w, res_h, res_text = parse_pixels(pix_raw)
    # C12300: Number of pixels 1536（H）× 150（V）
    if res_w is None:
        for k, v in specs.items():
            if re.search(r"pixel", k, re.I) and re.search(r"\d+\s*[x×]", str(v or ""), re.I):
                res_w, res_h, res_text = parse_pixels(v)
                if res_w:
                    break
    # C11800 dual-energy: no pixel row — derive from detection width / pitch
    if res_w is None:
        width_raw = pick(specs, "Detection width", "Detection width *1", "Detection width *2")
        pitch_raw = pick(specs, "Sensor element pitch", "Pixel pitch")
        if width_raw and pitch_raw:
            wm = re.search(r"([\d.]+)\s*mm", str(width_raw).replace("\xa0", " "), re.I)
            pm = re.search(r"([\d.]+)\s*mm", str(pitch_raw).replace("\xa0", " "), re.I)
            if wm and pm:
                try:
                    w_mm = float(wm.group(1))
                    p_mm = float(pm.group(1))
                    if p_mm > 0:
                        n_pix = int(round(w_mm / p_mm))
                        if 64 <= n_pix <= 20000:
                            res_w, res_h, res_text = n_pix, 1, str(n_pix)
                except ValueError:
                    pass

    rate_raw = pick(
        specs,
        "TDI line rate",
        "labelTdiLineRate",
        "TDI line rate （1×1）",
        "TDI line rate (1×1)",
    )
    # may include line speed m/min with kHz in parens
    if not rate_raw:
        rate_raw = pick(specs, "Line speed")
    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)
    if line_rate_khz is None and rate_raw:
        # "4.0 m/min to 200 m/min (0.167 kHz to 8.333 kHz)"
        line_rate_khz, line_rate_text = parse_line_rate(rate_raw)

    pixel = parse_pixel_size(
        pick(specs, "Cell size", "CCD pixel size", "Pixel pitch", "Sensor element pitch")
    )
    iface = map_interface(
        pick(specs, "Interface", "Digital interface", "Interface (Camera Link)")
    )
    lens = pick(specs, "Lens mount")
    if lens:
        if re.search(r"f-?mount", lens, re.I):
            lens = "F-mount"
        elif re.search(r"c-?mount", lens, re.I):
            lens = "C-mount"

    color = "Mono"
    color_zh = "黑白"
    # X-ray not really mono/color imaging in same sense
    if "x-ray" in family.lower() or "x-ray" in scan_type.lower():
        color, color_zh = "X-ray", "X射线"

    # TDI stages from vertical pixels if optical TDI
    tdi_stages = res_h if scan_type == "TDI" and res_h and res_h > 1 else None

    series = series_from_model(model, family)
    category = "TDI" if "TDI" in scan_type else ("X-ray线阵" if "X-ray" in scan_type else "线阵")
    if res_w:
        if res_w >= 6000:
            category = f"{category}-6K+" if "X-ray" not in category else category
        elif res_w >= 4000:
            category = f"{category}-4K" if "X-ray" not in category else category
        elif res_w >= 2000:
            category = f"{category}-2K" if "X-ray" not in category else category

    product_name = (
        pick(specs, "productName", "Camera type")
        or specs.get("_page_title")
        or f"{family} {model}"
    )

    return {
        "model": model,
        "brand": "滨松",
        "brand_en": "Hamamatsu",
        "series": series,
        "category": category,
        "scan_type": scan_type,
        "product_name": product_name,
        "family": family,
        "sensor": None,
        "sensor_raw": pick(specs, "Imaging device", "Scintillator", "Detection method"),
        "chip_vendor_guess": "Hamamatsu",
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": pick(specs, "Effective area", "X-ray sensitive area", "Detection width"),
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface,
        "lens_mount": lens,
        "tdi_stages": tdi_stages,
        "url": specs.get("_url"),
        "docs_url": None,
        "source": source,
        "status": "online",
        "scraped_at": scraped_at,
        "remark": pick(specs, "Readout mode"),
    }


def discover_and_fetch(*, include_xray: bool = True) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    detail_urls: dict[str, dict[str, Any]] = {}

    for cat in CATS:
        if cat["include_xray"] and not include_xray:
            continue
        print(f"[cat] {cat['id']} {cat['url']}", flush=True)
        try:
            r = http_get(cat["url"])
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        (RAW_DIR / f"cat_{cat['id']}.html").write_text(
            r.text[:600000], encoding="utf-8", errors="replace"
        )
        cards = extract_cards(r.text, cat["id"])
        print(f"  cards {len(cards)}", flush=True)
        for c in cards:
            url = c["detailUrl"]
            # fix truncated board urls from regex
            if not url.endswith(".html"):
                # try complete
                if re.search(r"C\d{5}", url) and "html" not in url:
                    url = url.rstrip("/") + ".html"
            detail_urls[url] = {
                "family": cat["family"],
                "scan_type": cat["scan_type"],
                "card": c,
            }

    # known product detail URLs if card extract incomplete
    extras = [
        (f"{BASE}/eu/en/product/cameras/tdi-cameras/C10000-801.html", "TDI", "TDI"),
        (
            f"{BASE}/eu/en/product/cameras/board-level-tdi-cameras/C10000-A01.html",
            "Board-level TDI",
            "TDI",
        ),
        (
            f"{BASE}/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras/C14300series.html",
            "X-ray line scan",
            "X-ray-line",
        ),
        (
            f"{BASE}/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras/C14960series.html",
            "X-ray line scan",
            "X-ray-line",
        ),
        (
            f"{BASE}/eu/en/product/cameras/x-ray-line-scan-cameras/dual-energy-x-ray-line-scan-cameras/C11800series.html",
            "X-ray dual-energy line",
            "X-ray-line",
        ),
        (
            f"{BASE}/eu/en/product/cameras/x-ray-tdi-cameras/C17300series.html",
            "X-ray TDI",
            "X-ray-TDI",
        ),
        (
            f"{BASE}/eu/en/product/cameras/x-ray-tdi-cameras/C12300series.html",
            "X-ray TDI",
            "X-ray-TDI",
        ),
    ]
    for url, fam, st in extras:
        if include_xray is False and "X-ray" in fam:
            continue
        detail_urls.setdefault(url, {"family": fam, "scan_type": st, "card": {}})

    rows: list[dict[str, Any]] = []
    all_blocks: list[dict] = []
    for i, (url, meta) in enumerate(detail_urls.items(), 1):
        print(f"[detail] {i}/{len(detail_urls)} {url[-70:]}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)
            continue
        safe = re.sub(r"[^\w\-]+", "_", url)[-50:]
        (RAW_DIR / f"detail_{safe}.html").write_text(
            r.text[:600000], encoding="utf-8", errors="replace"
        )
        blocks = parse_detail_page(r.text, url)
        for b in blocks:
            b["_family"] = meta["family"]
            b["_scan_type"] = meta["scan_type"]
            all_blocks.append(b)
            row = map_block(
                b,
                family=meta["family"],
                scan_type=meta["scan_type"],
                scraped_at=scraped_at,
                source=url,
            )
            if row:
                rows.append(row)
        time.sleep(0.35)

    (RAW_DIR / "all_spec_blocks.json").write_text(
        json.dumps(all_blocks, ensure_ascii=False, indent=2), encoding="utf-8"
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
        row = map_block(
            b,
            family=b.get("_family") or "Hamamatsu",
            scan_type=b.get("_scan_type") or "line-scan",
            scraped_at=scraped_at,
            source=b.get("_url") or "cache",
        )
        if row:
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
                for f in (
                    "res_w",
                    "line_rate_khz",
                    "interface",
                    "pixel_um",
                    "lens_mount",
                )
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
    jpath = CLEAN_DIR / "hamamatsu_linescan_cameras.json"
    cpath = CLEAN_DIR / "hamamatsu_linescan_cameras.csv"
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
                "brand": "Hamamatsu",
                "brand_zh": "滨松",
                "category": "line-scan/TDI/X-ray",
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
        ("lens_mount", "镜头接口"),
        ("optical_format", "光学/探测宽度"),
        ("url", "产品页"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "滨松线阵TDI"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")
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
    ws.column_dimensions["G"].width = 36

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "滨松 Hamamatsu — TDI / X射线线扫（可见光普通线阵几乎无独立产品线）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A7"] = "数据来源: hamamatsu.com EU EN product/cameras"
    ws2["A8"] = "含光学 TDI + X射线线扫/TDI；无传统工业 2K–16K GigE 线阵目录"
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

    out1 = CLEAN_DIR / "hamamatsu_linescan_cameras.xlsx"
    out2 = DESKTOP / "滨松_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "滨松_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Hamamatsu line-scan/TDI adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--no-xray", action="store_true", help="optical TDI only")
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
        if args.no_xray:
            rows = [r for r in rows if "X-ray" not in (r.get("scan_type") or "")]
    else:
        rows = discover_and_fetch(include_xray=not args.no_xray)
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "hamamatsu_linescan_cameras.json").read_text(encoding="utf-8")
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
