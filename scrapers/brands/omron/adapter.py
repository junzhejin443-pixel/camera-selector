"""
Omron Sentech (欧姆龙) area-scan camera adapter — official site.

List: WordPress REST https://sentech.co.jp/wp-json/wp/v2/products
Filter: products_cate slug contains 'areacamera'
Detail: https://sentech.co.jp/en/products/{slug} HTML spec tables

Usage:
  python -m scrapers.brands.omron.adapter
  python -m scrapers.brands.omron.adapter --max-detail 40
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

BASE = "https://sentech.co.jp"
API_PRODUCTS = f"{BASE}/wp-json/wp/v2/products"
API_CATE = f"{BASE}/wp-json/wp/v2/products_cate"
RAW_DIR = _ROOT / "storage" / "raw" / "omron"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/html;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
    }
)


def http_get(url: str, params: dict | None = None, tries: int = 5, timeout: int = 60) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            print(f"  retry {i + 1}/{tries} {type(e).__name__}", flush=True)
            time.sleep(1.2 + i * 0.8)
    raise RuntimeError(f"GET failed {url}: {last}")


def fetch_area_category_ids() -> dict[int, str]:
    r = http_get(API_CATE, {"per_page": 100})
    cats = r.json()
    area: dict[int, str] = {}
    for c in cats:
        slug = (c.get("slug") or "").lower()
        name = c.get("name") or slug
        if "areacamera" in slug or "area-scan" in slug:
            area[int(c["id"])] = name
        # also TEC/uncooled SWIR under area
        if "swir-areacamera" in slug:
            area[int(c["id"])] = name
    print(f"[cate] area categories: {len(area)}", flush=True)
    for cid, name in sorted(area.items()):
        print(f"  {cid} {name}", flush=True)
    return area


def fetch_products_for_categories(cat_ids: list[int]) -> list[dict[str, Any]]:
    """Union of products in any area category."""
    by_id: dict[int, dict[str, Any]] = {}
    for cid in cat_ids:
        page = 1
        while True:
            r = http_get(
                API_PRODUCTS,
                {
                    "per_page": 100,
                    "page": page,
                    "products_cate": cid,
                    "_fields": "id,slug,link,title,products_cate,products_cate_interface,status",
                },
            )
            total_pages = int(r.headers.get("X-WP-TotalPages") or 1)
            batch = r.json()
            if not isinstance(batch, list):
                break
            for p in batch:
                by_id[int(p["id"])] = p
            print(
                f"  cate {cid} page {page}/{total_pages} +{len(batch)} uniq={len(by_id)}",
                flush=True,
            )
            if page >= total_pages or not batch:
                break
            page += 1
            time.sleep(0.25)
    return list(by_id.values())


def parse_spec_tables(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    params: dict[str, str] = {}
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2:
                k = cells[0].strip()
                v = cells[1].strip()
                if k and v and len(k) < 80:
                    params[k] = v
            elif len(cells) == 1 and ":" in cells[0]:
                k, _, v = cells[0].partition(":")
                if k and v:
                    params[k.strip()] = v.strip()
    return params


def pick(params: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in params.items():
            if k.lower() == pk.lower() or k.lower() in pk.lower():
                return pv
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    # STC-MBS1231CXP121 → MBS or STC-MBS
    m2 = re.match(r"STC-([A-Z]+)", m)
    if m2:
        return m2.group(1)
    m3 = re.match(r"([A-Z]+)", m)
    return m3.group(1) if m3 else "Omron"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "cxp-3" in low or "cxp3" in low:
        return "CXP3"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "10gige" in low or "10gig" in low:
        return "10GigE"
    if "5gige" in low:
        return "5GigE"
    if "gige" in low or "1000base" in low or "poe" in low and "ieee802.3" in low:
        if "usb" not in low:
            return "GigE"
    if "usb3" in low or "usb 3" in low or "usb3.0" in low:
        return "USB3"
    if "usb2" in low:
        return "USB2"
    if "camera link" in low or "cameralink" in low:
        return "CL"
    if "mipi" in low:
        return "CSI-2"
    if "opt-c" in low or "optc" in low:
        return "Opt-C:Link"
    if "gvif" in low:
        return "GVIF"
    if "uvc" in low:
        return "UVC"
    return normalize_interface(s) or s[:40]


def map_shutter(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.lower()
    if "global reset" in s and "rolling" in s:
        return "Global Reset & Rolling"
    if "global" in s and "rolling" in s:
        return "Global & Rolling"
    if "global" in s:
        return "Global"
    if "rolling" in s:
        return "Rolling"
    return raw.strip()


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    if raw:
        s = raw.strip()
        low = s.lower()
        if "swir" in low:
            return "SWIR", "SWIR"
        if "nir" in low and "color" in low:
            return "NIR", "彩色NIR"
        if "nir" in low:
            return "NIR", "NIR"
        if "mono" in low and "color" in low:
            return "Mono or Color", "彩色/黑白"
        if "mono" in low:
            return "Mono", "黑白"
        if "color" in low or "colour" in low:
            return "Color", "彩色"
        if "polar" in low:
            return "Polarization", "偏振"
    mu = (model or "").upper()
    if "SWIR" in mu or "UV" in mu:
        return ("SWIR", "SWIR") if "SWIR" in mu else ("UV", "UV")
    if "NIR" in mu:
        return "NIR", "NIR"
    # STC-MBS = mono, STC-MCS = color, STC-BBS/BCS board...
    if re.search(r"-M[BCE]", mu) or re.search(r"MBS|MBE|CMB|SBS|LBS", mu):
        return "Mono", "黑白"
    if re.search(r"-C[BCE]", mu) or re.search(r"MCS|MCE|CMC|SCS|LCS|BCS", mu):
        return "Color", "彩色"
    return None, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip().replace("″", '"').replace("”", '"')
    if s.lower() in {"others", "n/a", "na", "-"}:
        return None
    m = re.search(r"([\d./]+)\s*\"?", s)
    if m and re.fullmatch(r"[\d./]+", m.group(1).replace('"', "")):
        return f'{m.group(1).rstrip(chr(34))}"'
    return s


def map_lens(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    if re.search(r"c\s*mount", s, re.I):
        return "C-mount"
    if re.search(r"cs\s*mount", s, re.I):
        return "CS-mount"
    if re.search(r"f\s*mount", s, re.I):
        return "F-mount"
    if re.search(r"m12|s-mount", s, re.I):
        return "S-mount"
    if re.search(r"m42", s, re.I):
        return "M42"
    if re.search(r"m72", s, re.I):
        return "M72"
    return s[:40]


def extract_sensor(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    s = re.sub(r"^(SONY|Sony|ams OSRAM|ams|onsemi|Gpixel)\s+", "", s)
    s = re.sub(r"\s*\(TEC\)\s*", "", s, flags=re.I).strip()
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|PYTHON[\w-]+|CMV[\w-]+|"
        r"AR0[\w-]+|EV76[\w-]+|DR-[\w-]+|GLT?[\w-]+|SCG[\w-]+)",
        s,
        re.I,
    )
    if m:
        return m.group(1)
    return s[:40] if s else None


def map_detail(
    product: dict[str, Any],
    params: dict[str, str],
    scraped_at: str,
    en_url: str,
) -> dict[str, Any] | None:
    cam_type = pick(params, "Camera Type") or ""
    if cam_type and "area" not in cam_type.lower():
        return None  # line scan etc.

    model = pick(params, "Product Model") or ""
    if not model:
        title = (product.get("title") or {}).get("rendered") or product.get("slug") or ""
        model = re.sub(r"<[^>]+>", "", title).strip().upper()
    model = model.strip()
    if not model:
        return None

    # Effective Pixels: 4,096 (H) x 3,000 (V)
    pix = pick(params, "Effective Pixels", "Resolution") or ""
    res_w = res_h = res_text = None
    m = re.search(
        r"([\d,]+)\s*\(?\s*H\s*\)?\s*[x×*]\s*([\d,]+)\s*\(?\s*V\s*\)?",
        pix.replace(" ", ""),
        re.I,
    )
    if m:
        res_w = int(m.group(1).replace(",", ""))
        res_h = int(m.group(2).replace(",", ""))
        res_text = f"{res_w}x{res_h}"
    else:
        res_w, res_h, res_text = parse_resolution_hv(
            pix.replace("×", "x").replace("*", "x").replace(",", "")
        )
    if res_w and res_h:
        if res_h <= 4 and res_w >= 1024:
            # line scan residual
            return None
        if res_w > 30000 or res_h > 30000:
            res_w = res_h = res_text = None

    sensor_raw = pick(params, "Image Sensor", "Sensor")
    sensor = extract_sensor(sensor_raw)
    color, color_zh = map_color(pick(params, "Color / Monochrome", "Color"), model)
    shutter = map_shutter(pick(params, "Shutter Type", "Shutter"))
    optical = map_optical(pick(params, "Optical Size"))
    pixel = parse_pixel_um(pick(params, "Cell Size", "Pixel Size"))
    fps = parse_fps(pick(params, "Frame Rate", "Max Frame Rate"))
    # ignore Line Rate for area
    iface = map_interface(pick(params, "Interface", "Protocol"))
    # prefer Interface field
    iface2 = map_interface(pick(params, "Interface"))
    if iface2:
        iface = iface2
    lens = map_lens(pick(params, "Lens Mount"))
    mp = round(res_w * res_h / 1e6, 2) if res_w and res_h else None
    if not mp:
        res_label = pick(params, "Resolutions")
        if res_label:
            m = re.search(r"([\d.]+)\s*MP", res_label, re.I)
            if m:
                mp = float(m.group(1))

    return {
        "model": model,
        "brand": "欧姆龙",
        "brand_en": "Omron Sentech",
        "series": series_from_model(model),
        "product_name": model,
        "sensor": sensor,
        "sensor_raw": sensor_raw,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": fps,
        "interface": iface,
        "lens_mount": lens,
        "url": en_url,
        "docs_url": None,
        "product_id": product.get("id"),
        "slug": product.get("slug"),
        "source": "sentech.co.jp/wp-json+detail",
        "status": "online_detail" if params else "list_only",
        "scraped_at": scraped_at,
        "remark": None if cam_type else "Camera Type missing; kept if passed filters",
    }


def fetch_all(max_detail: int | None = None, sleep_s: float = 0.35) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    area_cats = fetch_area_category_ids()
    products = fetch_products_for_categories(list(area_cats.keys()))
    (RAW_DIR / "products_index.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[list] unique products in area cats: {len(products)}", flush=True)

    if max_detail is not None:
        products = products[:max_detail]
        print(f"[list] truncated to {len(products)}", flush=True)

    rows: list[dict[str, Any]] = []
    skipped_non_area = 0
    fail = 0
    for i, p in enumerate(products, 1):
        slug = p.get("slug") or ""
        en_url = f"{BASE}/en/products/{slug}"
        try:
            r = http_get(en_url, tries=4, timeout=50)
            if "en/products" not in r.url and slug:
                # fallback JP
                r = http_get(f"{BASE}/products/{slug}", tries=3, timeout=50)
                en_url = r.url
            (RAW_DIR / f"detail_{slug[:60]}.html").write_text(
                r.text, encoding="utf-8", errors="ignore"
            )
            params = parse_spec_tables(r.text)
            row = map_detail(p, params, scraped_at, en_url)
            if row is None:
                skipped_non_area += 1
            else:
                rows.append(row)
        except Exception as e:
            fail += 1
            print(f"  detail fail {slug}: {e}", flush=True)
        if i % 20 == 0 or i == len(products):
            print(
                f"[detail] {i}/{len(products)} ok={len(rows)} "
                f"skip_non_area={skipped_non_area} fail={fail}",
                flush=True,
            )
        time.sleep(sleep_s)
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
    jpath = CLEAN_DIR / "omron_cameras.json"
    cpath = CLEAN_DIR / "omron_cameras.csv"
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
                "brand": "欧姆龙",
                "count": len(rows),
                "source": "sentech.co.jp",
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
            write_chips(build_index(with_s), prefix="omron_sensors")
        else:
            print("[chip] no sensor PN", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("brand_en", "品牌英文"),
        ("series", "系列"),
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
    ws.title = "欧姆龙面阵"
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
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["U"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "欧姆龙 Omron Sentech — 面阵工业相机（官网 sentech.co.jp）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A7"] = f"有镜头接口: {sum(1 for r in rows if r.get('lens_mount'))}"
    ws2["A8"] = f"有产品页: {sum(1 for r in rows if r.get('url'))}"
    ws2["A9"] = "数据来源: sentech.co.jp WP products + EN detail tables"
    ws2["A11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "omron_cameras.xlsx"
    out2 = DESKTOP / "欧姆龙_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "欧姆龙_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Omron Sentech area-scan cameras")
    ap.add_argument("--max-detail", type=int, default=None, help="limit detail fetches")
    ap.add_argument("--sleep", type=float, default=0.35)
    args = ap.parse_args()
    rows = fetch_all(max_detail=args.max_detail, sleep_s=args.sleep)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "omron_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common(12))
    print("[summary] shutter", Counter(r.get("shutter") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"shutter={sum(1 for r in clean if r.get('shutter'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"lens={sum(1 for r in clean if r.get('lens_mount'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
