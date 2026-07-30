"""
Teledyne Photometrics scientific area-scan adapter.

Source: product pages on teledynevisionsolutions.com (Photometrics line).

Usage:
  python -m scrapers.brands.photometrics.adapter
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
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.teledynevisionsolutions.com"
RAW_DIR = _ROOT / "storage" / "raw" / "photometrics"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Curated Photometrics product family pages (not other Teledyne brands)
PRODUCT_SLUGS = [
    "kinetix",
    "iris",
    "prime-95b",
    "prime-bsi",
    "prime-bsi-express",
    "retiga-e",
    "retiga-ccd-family",
    "evolve",
]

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


def http_get(url: str, tries: int = 4, timeout: int = 55) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def series_from_name(name: str, slug: str) -> str:
    n = (name or "").upper()
    if "KINETIX22" in n or "KINETIX 22" in n:
        return "Kinetix22"
    if "KINETIX" in n:
        return "Kinetix"
    if "PRIME 95B" in n or "PRIME-95B" in n or "95B" in n:
        return "Prime 95B"
    if "BSI EXPRESS" in n or "BSI-EXP" in n:
        return "Prime BSI Express"
    if "PRIME BSI" in n or "PRIME-BSI" in n:
        return "Prime BSI"
    if "IRIS 15" in n or "IRIS-15" in n:
        return "Iris 15"
    if "IRIS 9" in n or "IRIS-9" in n:
        return "Iris 9"
    if "IRIS" in n:
        return "Iris"
    if "ELECTRO" in n or "LUMO" in n or "MICROPUBLISHER" in n or re.search(r"RETIGA\s*R\d", n):
        return "Retiga CCD"
    if re.search(r"RETIGA\s*E\d|RET-E\d", n) or "RETIGA E" in n:
        return "Retiga E"
    if "RETIGA" in n:
        return "Retiga CCD"
    if "EVOLVE" in n:
        return "Evolve"
    return slug.replace("-", " ").title()


def map_interface(raw: str | None, product_name: str, sku: str) -> str | None:
    blob = f"{raw or ''} {product_name or ''} {sku or ''}".upper()
    found: list[str] = []
    if "PCIE" in blob or "PCI-E" in blob:
        found.append("PCIe")
    if "USB 3.2" in (raw or "") or "USB3.2" in blob or "10 GBPS" in blob:
        found.append("USB3.2")
    elif "USB 3" in (raw or "") or "USB3" in blob:
        found.append("USB3")
    if "GIGE" in blob:
        found.append("GigE")
    if "CAMERALINK" in blob or re.search(r"\bCL\b", blob):
        found.append("CL")
    if not found:
        return None
    # keep multi if both listed on family, else single from name
    if "PCIE" in (product_name or "").upper() or "PCIE" in (sku or "").upper():
        return "PCIe"
    if "USB" in (product_name or "").upper() or re.search(r"USB|[^A-Z]C$", sku or "", re.I):
        if "PCIE" not in (sku or "").upper():
            for x in found:
                if x.startswith("USB"):
                    return x
    if len(found) == 1:
        return found[0]
    return " / ".join(found)


def map_color(raw: str | None, name: str) -> tuple[str | None, str | None]:
    blob = f"{raw or ''} {name or ''}".upper()
    if "MONO" in blob or re.search(r"(?<![A-Z])M(?=-|$)", name or ""):
        # SKUs often ...-M-C or ...-M-16-C
        if "COLOR" in blob and "MONO" not in blob:
            return "Color", "彩色"
        return "Mono", "黑白"
    if "COLOR" in blob or "COLOUR" in blob or "CLR" in blob:
        return "Color", "彩色"
    # Photometrics scientific mostly mono
    return "Mono", "黑白"


def parse_pixel(raw: str | None) -> float | None:
    if not raw:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:µm|um|μm)", raw, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", raw)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return parse_pixel_um(raw)


def parse_sensor(raw: str | None) -> tuple[str | None, str | None, str | None]:
    if not raw:
        return None, None, None
    s = raw.strip()
    m = re.search(
        r"((?:G[Pp]ixel\s+)?G[Ss]ense\s*\d+\s*[A-Za-z0-9-]*)|"
        r"(CCD\d+)|(IMX\d{3,}[A-Z0-9-]*)|(GMAX\d+[\w-]*)",
        s,
        re.I,
    )
    pn = None
    if m:
        raw_pn = next(g for g in m.groups() if g)
        pn = re.sub(r"(?i)gpixel\s+", "", raw_pn)
        pn = re.sub(r"\s+", "", pn)
        # Gsense400BSI / Gsense 400 BSI → GSENSE400BSI
        pn = re.sub(r"(?i)^gsense", "GSENSE", pn)
        pn = re.sub(r"(?i)bsi$", "BSI", pn)
    vendor = None
    low = s.lower()
    if "gpixel" in low:
        vendor = "Gpixel"
    elif "e2v" in low or "teledyne e2v" in low:
        vendor = "Teledyne e2v"
    elif "photometrics" in low or "kinetix sensor" in low:
        vendor = "Photometrics"
    elif pn:
        vendor = guess_sensor_vendor(pn)
    return pn, vendor, s


def split_product_cell(text: str) -> tuple[str, str | None]:
    """'Kinetix 01-KINETIX-M-C' → name, sku."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    m = re.search(r"(01-[A-Z0-9-]+)", t, re.I)
    sku = m.group(1).upper() if m else None
    name = t
    if sku:
        name = t[: m.start()].strip() or t
        # clean trailing junk like 'In Production'
        name = re.sub(r"\s+In Production.*$", "", name, flags=re.I).strip()
    name = re.sub(r"\s+Request Info.*$", "", name, flags=re.I).strip()
    # fix 'Retiga E9 01-RET- E9-M-C' style spaces in sku already handled
    if sku:
        sku = re.sub(r"\s+", "", sku)
    return name or t, sku


def res_from_mp_and_pixel(mp: float | None, pixel_um: float | None, fov: str | None) -> tuple:
    """Try derive WxH from FOV and pixel, else leave empty."""
    if not fov or not pixel_um:
        return None, None, None
    # '20.8 x 20.8 mm' or '13.3 x 13.3 mm'
    m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*mm", fov, re.I)
    if not m:
        return None, None, None
    try:
        w_mm, h_mm = float(m.group(1)), float(m.group(2))
        # reject garbage like 21.5.6
        res_w = int(round(w_mm * 1000 / pixel_um))
        res_h = int(round(h_mm * 1000 / pixel_um))
        if res_w < 100 or res_h < 100 or res_w > 20000:
            return None, None, None
        return res_w, res_h, f"{res_w}x{res_h}"
    except (ValueError, ZeroDivisionError):
        return None, None, None


def parse_kv_table(soup: BeautifulSoup) -> dict[str, str]:
    kv: dict[str, str] = {}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        # 2-col key value
        for tr in rows:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) == 2 and cells[0] and cells[1]:
                if len(cells[0]) < 60 and "product" not in cells[0].lower():
                    kv.setdefault(cells[0].strip(), cells[1].strip())
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if not dd:
            continue
        k = dt.get_text(" ", strip=True)
        v = dd.get_text(" ", strip=True)
        if k and v:
            kv.setdefault(k, v)
    return kv


def pick_kv(kv: dict[str, str], *names: str) -> str | None:
    lower = {k.lower(): v for k, v in kv.items()}
    for n in names:
        if n.lower() in lower:
            return lower[n.lower()]
        for k, v in lower.items():
            if n.lower() in k:
                return v
    return None


def parse_variant_tables(soup: BeautifulSoup, page_url: str, slug: str, family_kv: dict[str, str]) -> list[dict[str, Any]]:
    rows_out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if len(trs) < 2:
            continue
        headers = [c.get_text(" ", strip=True) for c in trs[0].find_all(["th", "td"])]
        hlow = [h.lower() for h in headers]
        if not any("product" in h for h in hlow):
            continue
        if not any(h in {"mp", "fps"} or "pixel" in h or "fov" in h for h in hlow):
            # need at least some camera columns
            if not any("mp" in h or "fps" in h for h in hlow):
                continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(hlow):
                    if n == h or n in h:
                        return i
            return None

        i_prod = col("product")
        i_mp = col("mp")
        i_fps = col("fps")
        i_pix = col("pixel size", "pixel")
        i_sensor = col("sensor")
        i_fov = col("fov")
        i_status = col("status")
        i_qe = col("qe")
        if i_prod is None:
            continue

        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_prod:
                continue
            prod_cell = cells[i_prod].strip()
            if not prod_cell or prod_cell.lower() == "product":
                continue
            name, sku = split_product_cell(prod_cell)
            if not re.search(
                r"Kinetix|Prime|Iris|Retiga|Evolve|MicroPublisher|ELECTRO|LUMO",
                name + (sku or ""),
                re.I,
            ):
                continue

            def cget(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip()
                return v or None

            mp = parse_mp(cget(i_mp))
            fps = parse_fps(cget(i_fps))
            pixel_um = parse_pixel(cget(i_pix) or pick_kv(family_kv, "Pixel Size"))
            sensor_raw = cget(i_sensor) or pick_kv(family_kv, "Sensor Model", "Sensor type", "Sensor Technology")
            sensor, vendor, sraw = parse_sensor(sensor_raw)
            if sensor_raw and not sensor and "sCMOS" in (sensor_raw or ""):
                sraw = sensor_raw
            fov = cget(i_fov) or pick_kv(family_kv, "Field of View", "Field Of View")
            res_w, res_h, res_text = res_from_mp_and_pixel(mp, pixel_um, fov)
            # explicit resolution in family kv
            if not res_w:
                res_raw = pick_kv(family_kv, "Resolution")
                if res_raw:
                    res_w, res_h, res_text = parse_resolution_hv(
                        res_raw.replace("×", "x").replace("*", "x")
                    )
            iface = map_interface(
                pick_kv(family_kv, "Supported Interfaces", "Interface"),
                name,
                sku or "",
            )
            shutter = normalize_shutter(pick_kv(family_kv, "Shutter type", "Shutter Type"))
            color, color_zh = map_color(pick_kv(family_kv, "Color/Mono", "Color"), name + " " + (sku or ""))
            optical = None
            if fov:
                optical = fov if "mm" in fov.lower() else f"{fov} mm"
            diag = pick_kv(family_kv, "Sensor Diagonal", "Sensor Diag.")
            if diag and not optical:
                optical = diag

            status_raw = cget(i_status) or ""
            status = "online"
            if re.search(r"legacy|discontinu|obsolete", status_raw + name + slug, re.I):
                status = "legacy"
            if slug == "evolve" or "legacy" in (soup.title.get_text() if soup.title else "").lower():
                if "evolve" in name.lower() or slug == "evolve":
                    status = "legacy"

            remark_parts = []
            if sku:
                remark_parts.append(f"sku={sku}")
            qe = cget(i_qe) or pick_kv(family_kv, "Quantum Efficiency", "QE (Mono)")
            if qe:
                remark_parts.append(f"QE={qe}")
            rn = pick_kv(family_kv, "Read Noise (median)", "Read Noise")
            # prefer row read noise if column exists
            for hi, h in enumerate(hlow):
                if "read noise" in h and hi < len(cells) and cells[hi].strip():
                    rn = cells[hi].strip()
                    break
            if rn:
                remark_parts.append(f"read_noise={rn}")
            if status_raw and "production" not in status_raw.lower():
                remark_parts.append(status_raw[:40])

            rows_out.append(
                {
                    "model": name,
                    "sku": sku,
                    "brand": "Photometrics",
                    "brand_en": "Teledyne Photometrics",
                    "series": series_from_name(name, slug),
                    "category": "Scientific",
                    "product_name": name,
                    "sensor": sensor,
                    "sensor_raw": sraw or sensor_raw,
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
                    "lens_mount": pick_kv(family_kv, "Lens Mount"),
                    "url": page_url.rstrip("/") + "/",
                    "docs_url": None,
                    "source": f"teledynevisionsolutions.com/products/{slug}",
                    "status": status,
                    "scraped_at": date.today().isoformat(),
                    "remark": "; ".join(remark_parts) if remark_parts else None,
                    "page_slug": slug,
                }
            )
    return rows_out


def parse_single_from_kv(soup: BeautifulSoup, page_url: str, slug: str, family_kv: dict[str, str]) -> list[dict[str, Any]]:
    """When no variant table (e.g. Prime BSI Express)."""
    title = soup.title.get_text(strip=True) if soup.title else slug
    # h1 preferred
    h1 = soup.find("h1")
    name = h1.get_text(" ", strip=True) if h1 else title.split("|")[0].strip()
    if re.search(r"01-[A-Z0-9-]+", name) and len(name) < 40:
        # page is SKU-only title
        name = "Prime BSI Express" if "bsi-express" in slug or "BSI-EXP" in name.upper() else name
    sku = None
    m = re.search(r"(01-[A-Z0-9-]+)", family_kv.get("Model", "") + " " + page_url + " " + title, re.I)
    if not m:
        m = re.search(r"(01-PRIME-BSI-EXP[A-Z0-9-]*)", soup.get_text(" ", strip=True)[:2000], re.I)
    if m:
        sku = m.group(1).upper()

    res_raw = pick_kv(family_kv, "Resolution")
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(res_raw.replace("×", "x"))
    mp = parse_mp(pick_kv(family_kv, "Megapixels", "MP"))
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    fps = parse_fps(pick_kv(family_kv, "Max Frame Rate Standard", "Frame Rate", "FPS"))
    pixel_um = parse_pixel(pick_kv(family_kv, "Pixel Size"))
    sensor, vendor, sraw = parse_sensor(pick_kv(family_kv, "Sensor Model", "Sensor type", "Sensor Technology"))
    iface = map_interface(
        pick_kv(family_kv, "Supported Interfaces", "Port", "Interface"),
        name,
        sku or "",
    )
    if not iface and pick_kv(family_kv, "Port"):
        iface = map_interface(pick_kv(family_kv, "Port"), name, sku or "")
    shutter = normalize_shutter(pick_kv(family_kv, "Shutter type", "Shutter Type"))
    color, color_zh = map_color(pick_kv(family_kv, "Color/Mono"), name)
    fov = pick_kv(family_kv, "Field of View", "Field Of View")
    optical = fov or pick_kv(family_kv, "Sensor Diagonal")

    if not any([res_w, mp, fps, sensor, pixel_um]):
        return []

    return [
        {
            "model": name,
            "sku": sku,
            "brand": "Photometrics",
            "brand_en": "Teledyne Photometrics",
            "series": series_from_name(name, slug),
            "category": "Scientific",
            "product_name": name,
            "sensor": sensor,
            "sensor_raw": sraw,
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
            "interface": iface or "USB3",
            "lens_mount": pick_kv(family_kv, "Lens Mount"),
            "url": page_url.split("?")[0].rstrip("/") + "/",
            "docs_url": None,
            "source": f"teledynevisionsolutions.com/products/{slug}",
            "status": "online",
            "scraped_at": date.today().isoformat(),
            "remark": f"sku={sku}" if sku else None,
            "page_slug": slug,
        }
    ]


def parse_product_page(html: str, page_url: str, slug: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    family_kv = parse_kv_table(soup)
    rows = parse_variant_tables(soup, page_url, slug, family_kv)
    if not rows:
        rows = parse_single_from_kv(soup, page_url, slug, family_kv)
    return rows


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, Any]] = []
    for i, slug in enumerate(PRODUCT_SLUGS, 1):
        url = f"{BASE}/products/{slug}/"
        print(f"[{i}/{len(PRODUCT_SLUGS)}] {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  fail {e}", flush=True)
            continue
        (RAW_DIR / f"detail_{slug}.html").write_text(r.text, encoding="utf-8", errors="replace")
        part = parse_product_page(r.text, r.url, slug)
        print(f"  rows={len(part)}", flush=True)
        for p in part:
            print(
                f"    {p.get('model')!r} mp={p.get('mp')} fps={p.get('fps')} "
                f"iface={p.get('interface')} sensor={p.get('sensor')}",
                flush=True,
            )
        all_rows.extend(part)
        time.sleep(0.3)
    (RAW_DIR / "product_slugs.json").write_text(json.dumps(PRODUCT_SLUGS, indent=2), encoding="utf-8")
    return all_rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("sku") or r.get("model") or "").strip().upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        score = lambda x: sum(1 for k in ("res_w", "fps", "sensor", "mp", "interface") if x.get(k))
        if score(r) > score(prev):
            best[key] = r
    out = list(best.values())
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "photometrics_cameras.json"
    cpath = CLEAN_DIR / "photometrics_cameras.csv"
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
                "brand": "Photometrics",
                "count": len(rows),
                "source": "teledynevisionsolutions.com Photometrics products",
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
            write_chips(build_index(with_s), prefix="photometrics_sensors")
        else:
            print("[chip] no chip PN", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("sku", "订货号"),
        ("brand", "品牌"),
        ("brand_en", "品牌英文"),
        ("series", "系列"),
        ("category", "分类"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器原文"),
        ("chip_vendor_guess", "芯片厂家猜测"),
        ("res_w", "分辨率宽"),
        ("res_h", "分辨率高"),
        ("res_text", "分辨率"),
        ("mp", "像素数_MP"),
        ("pixel_um", "像元_um"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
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
    ws.title = "Photometrics面阵"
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
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows)+1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 32
    ws.column_dimensions["V"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Teledyne Photometrics — 科学面阵（sCMOS/CCD/EMCCD）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: teledynevisionsolutions.com Photometrics product pages"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "状态"
    for i, (k, v) in enumerate(Counter(r.get("status") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "photometrics_cameras.xlsx"
    out2 = DESKTOP / "Photometrics_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Photometrics_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Teledyne Photometrics scientific cameras").parse_args()
    rows = fetch_all()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "photometrics_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] status", Counter(r.get("status") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"mp={sum(1 for r in clean if r.get('mp'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
