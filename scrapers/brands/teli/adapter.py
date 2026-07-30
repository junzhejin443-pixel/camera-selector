"""
Toshiba Teli (TELI) industrial area-scan adapter — official product pages.

Sources:
  https://www.toshiba-teli.co.jp/en/products/industrial-camera/index.htm
  Detail pages with multi-column Model / specs tables.

Usage:
  python -m scrapers.brands.teli.adapter
  python -m scrapers.brands.teli.adapter --include-offline
  python -m scrapers.brands.teli.adapter --max-pages 8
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
from bs4 import BeautifulSoup, Tag
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.toshiba-teli.co.jp"
INDEX_URL = f"{BASE}/en/products/industrial-camera/index.htm"
CAM_BASE = f"{BASE}/en/products/industrial-camera/"
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "teli"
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

PRODUCT_HREF_RE = re.compile(
    r"(?:usb-camera|gige-camera|cameralink|coaxpress-camera)[^\"']*\.htm",
    re.I,
)


def http_get(url: str, tries: int = 5, timeout: int = 50) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i * 0.4)
    raise RuntimeError(f"GET failed {url}: {last}")


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    for pref in (
        "DDU",
        "DU",
        "BU",
        "BG",
        "BC",
        "CSC",
        "EX",
        "F50",
        "F81",
        "F123",
        "F162",
        "F204",
        "F246",
        "F",
    ):
        if m.startswith(pref):
            if pref.startswith("F") and pref != "F":
                return "F-U10"
            if pref == "F":
                return "F-U10"
            return pref
    mm = re.match(r"([A-Z]+)", m)
    return mm.group(1) if mm else "TELI"


def map_interface(raw: str | None, model: str | None = None, page: str | None = None) -> str | None:
    blob = f"{raw or ''} {model or ''} {page or ''}".upper()
    low = blob.lower().replace(" ", "")
    if "dual" in low and "usb" in low or "ddu" in low or "2*u3" in low:
        return "Dual-USB3"
    if "10gbps" in low or "usb 10" in low or "u10" in (model or "").upper() or "f10" in (page or "").lower():
        if "usb" in low or "U10" in blob or "F10" in blob:
            return "USB10"
    if "coaxpress" in low or "cxp-12" in low or "cxp12" in low:
        if "cxp-12" in low or "cxp12" in low:
            return "CXP12"
        if "cxp-6" in low or "cxp6" in low:
            return "CXP6"
        return "CXP"
    if "camera link" in low or "cameralink" in low or "pocl" in low:
        return "CL"
    if "gige" in low or "gigabit" in low or "1000base" in low:
        return "GigE"
    if "usb" in low:
        return "USB3"
    mu = (model or "").upper()
    if mu.startswith("DDU"):
        return "Dual-USB3"
    if mu.startswith(("BU", "DU")) or "U10" in mu:
        return "USB10" if "U10" in mu else "USB3"
    if mu.startswith("BG"):
        return "GigE"
    if mu.startswith(("BC", "CSC")):
        return "CL"
    if mu.startswith("EX"):
        return "CXP"
    if re.match(r"F\d", mu):
        return "USB10"
    return None


def map_color(model: str, color_type: str | None = None) -> tuple[str | None, str | None]:
    ct = (color_type or "").upper()
    if "NIR" in ct or "NEAR" in ct:
        return "NIR", "NIR"
    if "B/W" in ct or "MONO" in ct or ct in {"B/W MAX.", "B/W MAX", "BW"}:
        return "Mono", "黑白"
    if "COLOR" in ct or "BAYER" in ct:
        return "Color", "彩色"

    m = (model or "").upper()
    if m.endswith("MN") or re.search(r"(?<![A-Z])MN(?![A-Z])", m):
        return "NIR", "NIR"
    # CSC: BMP / BM = mono, CMP / CM = color
    if "BMP" in m or re.search(r"BM\d", m) or m.endswith("BM18"):
        return "Mono", "黑白"
    if "CMP" in m or re.search(r"CM\d", m):
        return "Color", "彩色"
    # F series: MG mono, CF color
    if re.search(r"U10MG$", m) or m.endswith("MG"):
        if "MC" not in m:
            return "Mono", "黑白"
    if re.search(r"U10CF$", m) or m.endswith("CF"):
        return "Color", "彩色"
    # BU/BG/BC/DU: MC / MCG / MCF = color; M / MG = mono
    if re.search(r"MC[GF]?$", m) or re.search(r"MCF$", m) or "MCG" in m or "MCF" in m:
        return "Color", "彩色"
    if re.search(r"MC$", m):
        return "Color", "彩色"
    if m.endswith("C") and not m.endswith("MC"):
        # EX670AMCG-X style
        if "CG" in m or "MC" in m:
            return "Color", "彩色"
    if re.search(r"AMCG|MCG|LMCG|LMCF", m):
        return "Color", "彩色"
    if re.search(r"AMG|LMG|MG$", m) or re.search(r"(?<!C)M$", m) or re.search(r"MG-X$", m):
        return "Mono", "黑白"
    if "COLOR" in m or re.search(r"C-X$", m) or "MCG" in m:
        return "Color", "彩色"
    # default by suffix letter
    if m.endswith("G") and "C" not in m[-4:]:
        return "Mono", "黑白"
    n = normalize_color(color_type)
    if n == "Mono":
        return "Mono", "黑白"
    if n == "Color":
        return "Color", "彩色"
    return None, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    s = re.sub(r"\s*type\s*", "", s, flags=re.I).strip()
    s = re.sub(r"\s*\(.*?\)\s*", "", s).strip()  # drop (APS-C) optional keep?
    # restore APS-C if was only content
    if "APS" in str(raw).upper():
        return fix_optical_format(raw) or str(raw).strip()
    if re.fullmatch(r"[\d./]+", s):
        return f'{s}"'
    if re.match(r"\d+/\d+", s) or re.match(r"[\d.]+$", s):
        return fix_optical_format(s) or f'{s}"'
    return fix_optical_format(s) or s


def extract_sensor(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    s = raw.strip()
    if re.search(r"teli\s*original|original", s, re.I):
        return "TELI Original", "Toshiba Teli"
    m = re.search(
        r"(IMX[\w\-]+|GMAX[\w\-]+|CMV[\w\-]+|EV\d[\w\-]*|EV2S[\w\-]+|"
        r"XGS[\w\-]+|ICX[\w\-]+|PYTHON[\w\-]+|AR[\w\-]+|T\d{3,})",
        s,
        re.I,
    )
    if m:
        pn = m.group(1)
        # strip package suffix LLR/LQR common on Sony
        pn_base = re.sub(r"(LLR|LQR|LUR)$", "", pn, flags=re.I)
        vendor = guess_sensor_vendor(pn_base) or guess_sensor_vendor(pn)
        if pn.upper().startswith("EV"):
            vendor = "Teledyne e2v"
        if pn.upper().startswith("XGS"):
            vendor = "onsemi"
        return pn_base or pn, vendor
    return s.split()[0] if s else None, guess_sensor_vendor(s)


def clean_model(tok: str) -> str | None:
    t = re.sub(r"\s+", "", (tok or "").strip())
    if not t or t.lower() in {"model", "beforechange", "afterchange"}:
        return None
    # valid TELI model patterns
    if re.match(
        r"^(BU|BG|BC|DU|DDU|CSC|EX|F\d)",
        t,
        re.I,
    ):
        return t.upper()
    return None


def collect_product_urls(html: str) -> list[tuple[str, str]]:
    """Return list of (url, list_text). Same URL may appear with different model lines."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[tuple[str, str]] = []
    seen_pair: set[tuple[str, str]] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].split("#")[0]
        if not PRODUCT_HREF_RE.search(href):
            continue
        if href.startswith("http"):
            url = href
        else:
            url = urljoin(CAM_BASE, href)
        text = a.get_text(" ", strip=True)
        key = (url, text)
        if key in seen_pair:
            continue
        seen_pair.add(key)
        out.append((url, text))
    return out


def parse_list_entry(text: str, url: str) -> list[dict[str, Any]]:
    """Expand 'BU040M / BU040MG / ...' list lines into skeleton rows."""
    if not text:
        return []
    # models before first long number/MP
    models = re.findall(
        r"\b((?:BU|BG|BC|DU|DDU|CSC|EX|F\d+)[A-Z0-9\-]+)\b",
        text,
        re.I,
    )
    fps = parse_fps(text)
    mp_m = re.search(r"([\d.]+)\s*MP\b", text, re.I)
    mp = float(mp_m.group(1)) if mp_m else None
    opt_m = re.search(
        r"(\d+(?:/\d+)?(?:\.\d+)?)\s*type|(APS-C|1\.1|2/3|1/2\.9)",
        text,
        re.I,
    )
    optical = None
    if opt_m:
        optical = map_optical(opt_m.group(0).replace("type", "").strip())

    rows = []
    for model in models:
        model = model.upper()
        color, color_zh = map_color(model)
        iface = map_interface(None, model, url)
        rows.append(
            {
                "model": model,
                "brand": "TELI",
                "series": series_from_model(model),
                "category": series_from_model(model),
                "product_name": model,
                "sensor": None,
                "sensor_raw": None,
                "chip_vendor_guess": None,
                "res_w": None,
                "res_h": None,
                "res_text": None,
                "pixel_um": None,
                "optical_format": optical,
                "shutter": None,
                "color": color,
                "color_zh": color_zh,
                "mp": mp,
                "fps": fps,
                "interface": iface,
                "lens_mount": None,
                "url": url,
                "docs_url": None,
                "source": "toshiba-teli.co.jp/list",
                "status": "online_list",
                "scraped_at": date.today().isoformat(),
                "remark": text[:100] if text else None,
            }
        )
    return rows


def _table_models(table: Tag) -> list[tuple[int, str]]:
    for tr in table.find_all("tr")[:5]:
        cells = tr.find_all(["th", "td"])
        if not cells:
            continue
        label = cells[0].get_text(" ", strip=True).strip().lower()
        if label not in {"model", "models"}:
            continue
        models: list[tuple[int, str]] = []
        for i, c in enumerate(cells):
            if i == 0:
                continue
            # cell may contain two models joined
            txt = c.get_text(" ", strip=True)
            for part in re.split(r"[/,]", txt):
                m = clean_model(part)
                if m:
                    models.append((i, m))
        if models:
            return models
    return []


def parse_detail_page(html: str, page_url: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        models = _table_models(table)
        if not models:
            continue
        # label -> cells
        labels: dict[str, list[str]] = {}
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) < 2:
                continue
            lab = cells[0].strip().lower()
            labels[lab] = cells

        def col_val(keys: list[str], col_idx: int) -> str | None:
            for lk in keys:
                for k, cells in labels.items():
                    if lk in k:
                        if col_idx < len(cells):
                            v = cells[col_idx].strip()
                            if v and v not in {"-", "—", "N/A"}:
                                return v
                        # rowspan: sometimes value only in col 1
                        if len(cells) == 2 and col_idx > 1:
                            v = cells[1].strip()
                            if v and v not in {"-", "—"}:
                                return v
            return None

        # Detect colspan: single value row has 2 cells for multi models
        for col_idx, model in models:
            color_type = col_val(["color type", "color/mono"], col_idx)
            iface_raw = col_val(["interface"], col_idx)
            sensor_raw = col_val(["imager model", "sensor model", "sensor"], col_idx)
            res_raw = col_val(["resolution"], col_idx)
            fps_raw = col_val(["frame rate", "fps"], col_idx)
            pixel_raw = col_val(["pixel size"], col_idx)
            optical_raw = col_val(["image size", "optical"], col_idx)
            shutter_raw = col_val(["electronic shutter method", "shutter"], col_idx)
            mp_raw = col_val(["pixels"], col_idx)

            res_w = res_h = res_text = None
            if res_raw:
                cleaned = (
                    res_raw.replace(",", "")
                    .replace("（", "(")
                    .replace("）", ")")
                    .replace("×", "x")
                )
                mres = re.search(
                    r"(\d{3,5})\s*(?:\(\s*H\s*\))?\s*[xX]\s*(\d{3,5})",
                    cleaned,
                )
                if mres:
                    res_w, res_h = int(mres.group(1)), int(mres.group(2))
                    res_text = f"{res_w}x{res_h}"
                else:
                    res_w, res_h, res_text = parse_resolution_hv(cleaned)

            sensor, vendor = extract_sensor(sensor_raw)
            color, color_zh = map_color(model, color_type)
            # refine color if table is mono-only vs color-only group
            fps = parse_fps(fps_raw)
            pixel_um = parse_pixel_um(pixel_raw)
            optical = map_optical(optical_raw)
            shutter = None
            if shutter_raw:
                if "global" in shutter_raw.lower() and "rolling" in shutter_raw.lower():
                    shutter = "Global"  # random trigger still GS typically
                elif "global" in shutter_raw.lower():
                    shutter = "Global"
                elif "rolling" in shutter_raw.lower():
                    shutter = "Rolling"
                else:
                    shutter = normalize_shutter(shutter_raw)
            iface = map_interface(iface_raw, model, page_url)
            mp = parse_mp(mp_raw)
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)

            out.append(
                {
                    "model": model,
                    "brand": "TELI",
                    "series": series_from_model(model),
                    "category": series_from_model(model),
                    "product_name": model,
                    "sensor": sensor,
                    "sensor_raw": sensor_raw,
                    "chip_vendor_guess": vendor,
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel_um,
                    "optical_format": optical,
                    "shutter": shutter,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": fps,
                    "interface": iface,
                    "lens_mount": None,
                    "url": page_url,
                    "docs_url": None,
                    "source": "toshiba-teli.co.jp/detail",
                    "status": "online_detail",
                    "scraped_at": date.today().isoformat(),
                    "remark": None,
                }
            )
    return out


def fetch_all(max_pages: int | None = None, delay: float = 0.25) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[list] GET {INDEX_URL}", flush=True)
    r = http_get(INDEX_URL)
    (RAW_DIR / "index.html").write_text(r.text, encoding="utf-8", errors="ignore")
    entries = collect_product_urls(r.text)
    print(f"[list] product pages={len(entries)}", flush=True)

    list_rows: list[dict[str, Any]] = []
    for url, text in entries:
        list_rows.extend(parse_list_entry(text, url))
    print(f"[list] expanded models={len(list_rows)}", flush=True)

    urls = []
    seen = set()
    for url, _ in entries:
        if url not in seen:
            seen.add(url)
            urls.append(url)
    if max_pages:
        urls = urls[:max_pages]

    detail_rows: list[dict[str, Any]] = []
    for i, url in enumerate(urls, 1):
        slug = url.rstrip("/").split("/")[-1]
        try:
            print(f"[detail] {i}/{len(urls)} {slug}", flush=True)
            rr = http_get(url)
            (RAW_DIR / f"detail_{slug}").write_text(
                rr.text, encoding="utf-8", errors="ignore"
            )
            part = parse_detail_page(rr.text, url)
            print(f"  models={len(part)}", flush=True)
            detail_rows.extend(part)
            time.sleep(delay)
        except Exception as e:
            print(f"  FAIL {e}", flush=True)

    by: dict[str, dict[str, Any]] = {}
    for row in list_rows:
        key = (row.get("model") or "").upper()
        if key:
            by[key] = row
    prefer = {
        "sensor",
        "sensor_raw",
        "chip_vendor_guess",
        "res_w",
        "res_h",
        "res_text",
        "pixel_um",
        "optical_format",
        "shutter",
        "mp",
        "fps",
        "interface",
        "color",
        "color_zh",
        "status",
        "source",
    }
    for row in detail_rows:
        key = (row.get("model") or "").upper()
        if not key:
            continue
        if key in by:
            base = by[key]
            for k, v in row.items():
                if v not in (None, "") and (base.get(k) in (None, "") or k in prefer):
                    base[k] = v
            base["status"] = "online_detail"
            base["source"] = "toshiba-teli.co.jp/detail"
        else:
            by[key] = row

    return list(by.values())


def load_offline(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    wb = load_workbook(path, data_only=True)
    ws = wb["总表"] if "总表" in wb.sheetnames else wb.active
    hdr = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    idx = {str(h).strip(): i for i, h in enumerate(hdr) if h}

    def cell(row: tuple, key: str) -> Any:
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else None

    out: list[dict[str, Any]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        brand = cell(row, "品牌")
        if not brand or str(brand).strip().upper() not in {"TELI", "TOSHIBA TELI", "TOSHIBA-TELI"}:
            continue
        model = str(cell(row, "型号") or "").strip()
        if not model:
            continue
        res_raw = cell(row, "分辨率")
        res_w = res_h = res_text = None
        if res_raw:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        color_raw = cell(row, "颜色")
        color = normalize_color(str(color_raw) if color_raw else None)
        color_zh = {"Mono": "黑白", "Color": "彩色", "NIR": "NIR"}.get(
            color or "", str(color_raw) if color_raw else None
        )
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor else None
        sensor_pn, vendor = extract_sensor(sensor_s) if sensor_s else (None, None)
        iface_raw = str(cell(row, "接口") or "")
        out.append(
            {
                "model": model,
                "brand": "TELI",
                "series": series_from_model(model),
                "category": "offline_0531",
                "product_name": model,
                "sensor": sensor_pn or sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": vendor or guess_sensor_vendor(sensor_s),
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell(row, "像元大小")),
                "optical_format": fix_optical_format(cell(row, "光学接口")),
                "shutter": normalize_shutter(cell(row, "曝光模式")),
                "color": color,
                "color_zh": color_zh,
                "mp": parse_mp(cell(row, "像素数")),
                "fps": parse_fps(cell(row, "帧率")),
                "interface": map_interface(iface_raw, model),
                "lens_mount": None,
                "url": INDEX_URL,
                "docs_url": None,
                "source": "offline_0531",
                "status": "offline_table",
                "scraped_at": date.today().isoformat(),
                "remark": "from 面阵对比分析表0531",
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {"online_detail": 3, "online_list": 2, "offline_table": 1}
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        if priority.get(r.get("status") or "", 0) > priority.get(prev.get("status") or "", 0):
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


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "teli_cameras.json"
    cpath = CLEAN_DIR / "teli_cameras.csv"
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
                "brand": "TELI",
                "count": len(rows),
                "source": "toshiba-teli.co.jp",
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
            write_chips(build_index(with_s), prefix="teli_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("chip_vendor_guess", "芯片厂家猜测"),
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
    ws.title = "TELI面阵"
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

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Toshiba Teli (TELI) — 工业面阵相机（官网）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: https://www.toshiba-teli.co.jp/en/products/industrial-camera/"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "teli_cameras.xlsx"
    out2 = DESKTOP / "TELI_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "TELI_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Toshiba Teli area-scan adapter")
    ap.add_argument("--include-offline", action="store_true")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--delay", type=float, default=0.25)
    args = ap.parse_args()

    rows = fetch_all(max_pages=args.max_pages, delay=args.delay)
    if args.include_offline:
        offline = load_offline(args.xlsx)
        online_keys = {re.sub(r"\s+", "", (r.get("model") or "").upper()) for r in rows}
        extra = [
            r
            for r in offline
            if re.sub(r"\s+", "", (r.get("model") or "").upper()) not in online_keys
        ]
        print(f"[offline] extra not online={len(extra)}", flush=True)
        rows.extend(extra)

    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "teli_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] status", Counter(r.get("status") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps') is not None)} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
