"""
PCO (Excelitas) area-scan camera adapter.

PCO is now under Excelitas Technologies.
Source: product pages on https://www.excelitas.com/product/pco*

Discover URLs first (optional):
  python -m scrapers.brands.pco._discover

Run:
  python -m scrapers.brands.pco.adapter
  python -m scrapers.brands.pco.adapter --refresh-urls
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
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.excelitas.com"
RAW_DIR = _ROOT / "storage" / "raw" / "pco"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")
URL_CACHE = RAW_DIR / "product_urls.json"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
)

SKIP_URL = re.compile(
    r"online-tools|hsr|horizon|software|accessories|adapter|scheimpflug|"
    r"recorder|tdi|line-scan|flim|firmware|\.pdf|\.zip",
    re.I,
)

SEED_URLS = [
    f"{BASE}/product/pcodimax-36-ds-st-clhs-high-speed-camera/",
    f"{BASE}/product/pcodimax-36-st-high-speed-camera/",
    f"{BASE}/product/pcodimax-cs1-high-speed-camera/",
    f"{BASE}/product/pcodimax-cs3-high-speed-camera/",
    f"{BASE}/product/pcodimax-cs4-high-speed-camera/",
    f"{BASE}/product/pcoedge-10-bi-clhs-scmos-camera/",
    f"{BASE}/product/pcoedge-10-bi-lt-clhs-scmos-camera/",
    f"{BASE}/product/pcoedge-26-clhs-scmos-camera/",
    f"{BASE}/product/pcoedge-26-ds-clhs-scmos-camera/",
    f"{BASE}/product/pcoedge-55-ds-clhs-scmos-camera/",
    f"{BASE}/product/pcoedge-94-bi-clhs-scmos-camera/",
    f"{BASE}/product/pcopixelfly-10-bi-clhs-camera/",
    f"{BASE}/product/pcopixelfly-13-swir/",
    f"{BASE}/product/pcopixelfly-14-ds-usb/",
    f"{BASE}/product/pcopixelfly-14-usb/",
    f"{BASE}/product/pcopixelfly-26-clhs-scmos-camera/",
]

CAT_URLS = [
    f"{BASE}/product-category/scientific-cameras",
    f"{BASE}/product-category/high-speed-cameras",
    f"{BASE}/product-category/industrial-cameras",
    f"{BASE}/product-category/intensified-cameras",
    f"{BASE}/product-category/pco",
]


def http_get(url: str, tries: int = 4, timeout: int = 55, **params) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params or None, timeout=timeout, allow_redirects=True)
            if r.status_code == 200 and "Just a moment" not in r.text:
                return r
            if r.status_code == 404:
                return None
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(1 + i)
    print(f"  [warn] GET failed {url}: {last}", flush=True)
    return None


def is_line_scan(url: str, model: str, title: str, remark: str | None) -> bool:
    blob = f"{url} {model} {title} {remark or ''}".lower()
    if "line-scan" in blob or "linescan" in blob or " tdi " in f" {blob} ":
        return True
    if "horizon" in blob:
        return True
    return False


def series_from_model(model: str) -> str:
    m = (model or "").lower().replace(" ", "")
    if "dimax" in m:
        return "dimax"
    if "edge" in m:
        return "edge"
    if "panda" in m:
        return "panda"
    if "pixelfly" in m:
        return "pixelfly"
    if "dicam" in m:
        return "dicam"
    if "ultraviolet" in m:
        return "ultraviolet"
    if m.startswith("pco."):
        part = m[4:].split(".")[0]
        return part or "pco"
    return "pco"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "clhs" in low or "cameralinkhs" in low or "camera link hs" in s.lower():
        return "CLHS"
    if "cameralink" in low or "camera link" in s.lower() or re.search(r"\bcl\b", s, re.I):
        return "CL"
    if "10gige" in low or "10gig" in low:
        return "10GigE"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "usb3" in low or "usb 3" in s.lower():
        return "USB3"
    if "usb2" in low or "usb 2" in s.lower():
        return "USB2"
    if "usb" in low:
        return "USB"
    if "cxp" in low or "coax" in low:
        return "CXP"
    return s[:48]


def map_color(model: str, title: str, specs: dict[str, str]) -> tuple[str | None, str | None]:
    blob = f"{model} {title} {' '.join(specs.values())}".upper()
    if "SWIR" in blob:
        return "SWIR", "SWIR"
    if "UV" in blob or "ULTRAVIOLET" in blob:
        return "UV", "UV"
    if re.search(r"\bCOLOR\b|\bCOLOUR\b|\bRGB\b", blob):
        return "Color", "彩色"
    # scientific mono is default for sCMOS PCO
    if "MONO" in blob or "MONOCHROME" in blob or "SCMOS" in blob or "BI " in blob or ".BI" in blob:
        return "Mono", "黑白"
    if "DICAM" in blob or "INTENSIF" in blob:
        return "Mono", "黑白"
    return "Mono", "黑白"


def model_from_title(title: str, url: str) -> str:
    t = (title or "").split("|")[0].strip()
    t = re.sub(
        r"\s*(High-speed Camera|sCMOS Camera|Camera|Industrial Camera).*$",
        "",
        t,
        flags=re.I,
    ).strip()
    if t.lower().startswith("pco"):
        return t
    slug = url.rstrip("/").split("/")[-1]
    # pcoedge-26-clhs-scmos-camera -> pco.edge 26 CLHS
    m = re.match(r"pco(edge|panda|dimax|pixelfly|dicam|ultraviolet)(.*)", slug, re.I)
    if m:
        fam = m.group(1).lower()
        rest = m.group(2).strip("-")
        # number part
        num = ""
        nm = re.match(r"([\d]+(?:-[\d]+)?|[a-z]+\d*)", rest, re.I)
        if nm:
            num = nm.group(1).replace("-", ".")
        return f"pco.{fam} {num}".strip()
    return slug


def parse_specs_table(soup: BeautifulSoup) -> dict[str, str]:
    specs: dict[str, str] = {}
    # Drupal field specifications
    for block in soup.select(".field--name-field-specifications, table"):
        for tr in block.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2 and cells[0] and cells[1]:
                key = cells[0].strip().rstrip(":")
                val = cells[1].strip()
                if key and val and len(key) < 80:
                    specs.setdefault(key, val)
    # definition lists
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd:
            k = dt.get_text(" ", strip=True).rstrip(":")
            v = dd.get_text(" ", strip=True)
            if k and v:
                specs.setdefault(k, v)
    return specs


def pick_spec(specs: dict[str, str], *names: str) -> str | None:
    lower_map = {k.lower(): v for k, v in specs.items()}
    for n in names:
        if n.lower() in lower_map:
            return lower_map[n.lower()]
        for k, v in lower_map.items():
            if n.lower() in k:
                return v
    return None


def optical_from_sensor_size(raw: str | None) -> str | None:
    if not raw:
        return None
    # "21.8 mm x 19.8 mm" or diagonal
    nums = re.findall(r"(\d+(?:\.\d+)?)\s*mm", raw, re.I)
    if len(nums) >= 2:
        try:
            w, h = float(nums[0]), float(nums[1])
            diag = (w**2 + h**2) ** 0.5
            return f"{diag:.1f} mm diag"
        except ValueError:
            pass
    d = re.search(r"(\d+(?:\.\d+)?)\s*mm", raw)
    if d:
        return f"{d.group(1)} mm"
    return raw[:40]


def parse_product(html: str, url: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    if not title or "page not found" in title.lower() or "404" in title:
        return None

    h1 = soup.find("h1")
    product_name = h1.get_text(" ", strip=True) if h1 else title.split("|")[0].strip()
    model = model_from_title(product_name, url)

    if is_line_scan(url, model, title, None):
        return None

    specs = parse_specs_table(soup)
    # fallback: scrape bare WxH / interface from body when Drupal specs empty
    body_text = soup.get_text("\n", strip=True)
    if not specs:
        m = re.search(r"(\d{3,5})\s*[×x]\s*(\d{3,5})\s*pixels?", body_text, re.I)
        if m:
            specs["Resolution"] = f"{m.group(1)} x {m.group(2)}"
        m = re.search(r"(\d+(?:\.\d+)?)\s*fps\b", body_text, re.I)
        if m:
            specs.setdefault("Frame rate", f"{m.group(1)} fps")
        if re.search(r"Camera Link HS|CLHS", body_text, re.I):
            specs.setdefault("Data interface", "Camera Link HS")
        elif re.search(r"\bGigE\b", body_text, re.I):
            specs.setdefault("Data interface", "GigE")
        elif re.search(r"USB\s*3", body_text, re.I):
            specs.setdefault("Data interface", "USB 3.0")
        if re.search(r"Global shutter", body_text, re.I):
            specs.setdefault("Shutter mode", "Global shutter")
        elif re.search(r"Rolling shutter", body_text, re.I):
            specs.setdefault("Shutter mode", "Rolling shutter")

    res_raw = pick_spec(specs, "Resolution", "resolution")
    res_w = res_h = res_text = None
    if res_raw:
        # clean HTML leftovers / multi-mode resolution (take first WxH)
        res_clean = (
            res_raw.replace("\xa0", " ")
            .replace("×", "x")
            .replace("*", "x")
            .replace("__BR__", " ")
            .replace("<br>", " ")
            .replace("<br/>", " ")
        )
        res_clean = re.sub(r"\s+", " ", res_clean).strip()
        # "1392 pixel x 1040 pixel (normal)" → normalize
        res_clean = re.sub(
            r"(\d+)\s*pixel\s*x\s*(\d+)\s*pixel",
            r"\1 x \2",
            res_clean,
            flags=re.I,
        )
        mres = re.search(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", res_clean, re.I)
        if mres:
            res_clean = f"{mres.group(1)} x {mres.group(2)}"
        res_w, res_h, res_text = parse_resolution_hv(res_clean)

    fps_raw = pick_spec(specs, "Frame rate", "Frame Rate", "Max. frame rate", "fps")
    fps = parse_fps(fps_raw) if fps_raw else None

    pixel_raw = pick_spec(specs, "Pixel size", "Pixel Size")
    pixel_um = parse_pixel_um(pixel_raw) if pixel_raw else None

    shutter_raw = pick_spec(specs, "Shutter mode", "Shutter", "Shutter type")
    shutter = normalize_shutter(shutter_raw)

    iface_raw = pick_spec(
        specs,
        "Data interface",
        "Interface",
        "Data Interface",
        "Camera interface",
    )
    interface = map_interface(iface_raw)

    mount_raw = pick_spec(specs, "Optical input", "Lens mount", "Mount", "Lens Mount")
    lens_mount = None
    if mount_raw:
        # F-mount, C-mount
        mounts = re.findall(r"([A-Z]-?mount)", mount_raw, re.I)
        lens_mount = ", ".join(dict.fromkeys(m.replace(" ", "") for m in mounts)) if mounts else mount_raw[:40]

    sensor_raw = pick_spec(specs, "Sensor", "Sensor type", "Image sensor", "Sensor technology")
    sensor = None
    if sensor_raw:
        # only keep real chip PNs; sCMOS/CCD/InGaAs are technology labels
        m = re.search(
            r"(IMX[\w-]+|GMAX[\w-]+|GSENSE[\w-]+|CMV[\w-]+|PYTHON[\w-]+|GSPRINT[\w-]+)",
            sensor_raw,
            re.I,
        )
        if m:
            sensor = m.group(1)
        # else leave sensor=None; keep sensor_raw for type (sCMOS etc.)
    chip_vendor = guess_sensor_vendor(sensor) if sensor else None

    sensor_size = pick_spec(specs, "Sensor size", "Sensor Size", "Image area")
    optical = optical_from_sensor_size(sensor_size)
    diag = pick_spec(specs, "Diagonal")
    if diag and not optical:
        optical = diag if "mm" in diag.lower() else f"{diag} mm"

    color, color_zh = map_color(model, product_name, specs)

    mp = None
    if res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    # category hint from url
    category = None
    lowu = url.lower()
    if "high-speed" in lowu or "dimax" in lowu:
        category = "high-speed"
    elif "dicam" in lowu or "intensif" in lowu:
        category = "intensified"
    elif "pixelfly" in lowu:
        category = "industrial"
    elif "edge" in lowu or "panda" in lowu:
        category = "scientific"
    else:
        category = "camera"

    remark_parts = []
    if "ds" in url.lower() or re.search(r"\bDS\b", product_name):
        remark_parts.append("double shutter / DS")
    if "bi" in url.lower() or re.search(r"\bbi\b", product_name, re.I):
        remark_parts.append("back-illuminated")
    if "lt" in url.lower() and "light" not in product_name.lower():
        remark_parts.append("LT variant")
    if sensor_raw and not sensor:
        remark_parts.append(f"sensor_type={sensor_raw[:40]}")

    # docs: first pdf datasheet link
    docs_url = None
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(" ", strip=True).lower()
        if ".pdf" in href.lower() and ("datasheet" in href.lower() or "datasheet" in text or "date sheet" in text):
            docs_url = urljoin(url, href)
            break
    if not docs_url:
        for a in soup.find_all("a", href=True):
            if ".pdf" in a["href"].lower() and "pco" in a["href"].lower():
                docs_url = urljoin(url, a["href"])
                break

    return {
        "model": model,
        "brand": "PCO",
        "brand_en": "PCO / Excelitas",
        "series": series_from_model(model),
        "category": category,
        "product_name": product_name,
        "sensor": sensor,
        "sensor_raw": sensor_raw,
        "chip_vendor_guess": chip_vendor,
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
        "interface": interface,
        "lens_mount": lens_mount,
        "url": url.rstrip("/") + "/",
        "docs_url": docs_url,
        "source": "excelitas.com/product/pco*",
        "status": "online",
        "scraped_at": date.today().isoformat(),
        "remark": "; ".join(remark_parts) if remark_parts else None,
    }


def discover_urls(refresh: bool = False) -> list[str]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    found: set[str] = set(SEED_URLS)

    if URL_CACHE.exists() and not refresh:
        try:
            cached = json.loads(URL_CACHE.read_text(encoding="utf-8"))
            for u in cached:
                if isinstance(u, str) and "/product/pco" in u.lower() and not SKIP_URL.search(u):
                    # normalize locale-free EN product pages
                    m = re.search(r"(https://www\.excelitas\.com)/?(?:cn|de|fr)?(/product/pco[a-z0-9\-]+)", u, re.I)
                    if m:
                        found.add(f"{m.group(1)}{m.group(2).lower().rstrip('/')}/")
                    elif u.startswith(BASE):
                        found.add(u.rstrip("/") + "/")
            print(f"[urls] cache {URL_CACHE.name}: {len(found)}", flush=True)
        except Exception as e:
            print(f"[urls] cache read fail: {e}", flush=True)

    # category harvest
    for cu in CAT_URLS:
        r = http_get(cu)
        if not r:
            continue
        cat = cu.rstrip("/").split("/")[-1]
        (RAW_DIR / f"cat_{cat}.html").write_text(r.text, encoding="utf-8", errors="replace")
        for m in re.finditer(r"/product/pco[a-z0-9\-]+", r.text, re.I):
            path = m.group(0).lower().rstrip("/")
            if SKIP_URL.search(path):
                continue
            found.add(f"{BASE}{path}/")
        print(f"[urls] cat {cat}: total={len(found)}", flush=True)
        time.sleep(0.3)

    # search harvest (expand)
    if refresh or len(found) < 20:
        for q in ["pco camera", "pco.edge", "pco.panda", "pco.dicam", "pco.pixelfly", "pco.dimax"]:
            for page in range(0, 6):
                r = http_get(f"{BASE}/search", keys=q, page=page)
                if not r:
                    break
                n0 = len(found)
                for m in re.finditer(r"/product/pco[a-z0-9\-]+", r.text, re.I):
                    path = m.group(0).lower().rstrip("/")
                    if SKIP_URL.search(path):
                        continue
                    found.add(f"{BASE}{path}/")
                print(f"[urls] search {q!r} p={page}: +{len(found)-n0} total={len(found)}", flush=True)
                if len(found) == n0 and page > 0:
                    break
                time.sleep(0.35)

    urls = sorted(found)
    URL_CACHE.write_text(json.dumps(urls, indent=2), encoding="utf-8")
    print(f"[urls] saved {len(urls)} → {URL_CACHE}", flush=True)
    return urls


def fetch_all(urls: list[str], *, use_cache: bool = True) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for i, url in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}] {url}", flush=True)
        slug = url.rstrip("/").split("/")[-1][:70]
        cache_path = RAW_DIR / f"detail_{slug}.html"
        html: str | None = None
        if use_cache and cache_path.exists() and cache_path.stat().st_size > 5000:
            html = cache_path.read_text(encoding="utf-8", errors="replace")
            print("  (cache)", flush=True)
        else:
            r = http_get(url)
            if not r:
                print("  skip (no response)", flush=True)
                continue
            html = r.text
            cache_path.write_text(html, encoding="utf-8", errors="replace")
            time.sleep(0.3)
        row = parse_product(html, url)
        if not row:
            print("  skip (parse/line-scan/empty)", flush=True)
            continue
        print(
            f"  model={row['model']!r} res={row.get('res_text')} fps={row.get('fps')} "
            f"iface={row.get('interface')} shutter={row.get('shutter')}",
            flush=True,
        )
        rows.append(row)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dups = 0
    for r in rows:
        key = (r.get("url") or r.get("model") or "").strip().lower()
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
    jpath = CLEAN_DIR / "pco_cameras.json"
    cpath = CLEAN_DIR / "pco_cameras.csv"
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
                "brand": "PCO",
                "count": len(rows),
                "source": "excelitas.com",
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
            write_chips(build_index(with_s), prefix="pco_sensors")
        else:
            # still write empty-ish sensors from sensor_raw type?
            print("[chip] no chip PN sensor fields; skip pco_sensors", flush=True)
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
        ("docs_url", "文档"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "PCO面阵"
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
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["E"].width = 40
    ws.column_dimensions["U"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "PCO / Excelitas — 面阵相机（已排除线扫/TDI/附件）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有快门: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A7"] = "数据来源: excelitas.com product pages (PCO brand)"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "分类分布"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "pco_cameras.xlsx"
    out2 = DESKTOP / "PCO_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "PCO_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="PCO / Excelitas area-scan cameras")
    ap.add_argument("--refresh-urls", action="store_true", help="re-discover product URLs via search")
    ap.add_argument("--urls-only", action="store_true", help="only refresh URL list")
    ap.add_argument("--no-cache", action="store_true", help="re-download detail pages")
    args = ap.parse_args()

    urls = discover_urls(refresh=args.refresh_urls)
    if args.urls_only:
        return
    rows = fetch_all(urls, use_cache=not args.no_cache)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "pco_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] category", Counter(r.get("category") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"shutter={sum(1 for r in clean if r.get('shutter'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
