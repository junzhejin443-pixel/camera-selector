"""
Photonfocus AG area-scan camera adapter — official Camera Finder.

Source: https://www.photonfocus.com/products/camerafinder/
Table: Product, Sensor, Optical Format, Resolution, MP, FPS, Interface

Excludes pure line-scan models (e.g. MV1-L2048, MV8-L8320).

Usage:
  python -m scrapers.brands.photonfocus.adapter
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
    parse_fps,
    parse_mp,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.photonfocus.com"
FINDER_URL = f"{BASE}/products/camerafinder/"
RAW_DIR = _ROOT / "storage" / "raw" / "photonfocus"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    }
)

# Category pages as fallback if finder empty
CATEGORY_URLS = [
    f"{BASE}/products/industrial-cameras/compact-industrial-cameras/",
    f"{BASE}/products/industrial-cameras/high-dynamic-range-cameras/",
    f"{BASE}/products/industrial-cameras/high-speed-cameras/",
    f"{BASE}/products/industrial-cameras/high-resolution-cameras/",
    f"{BASE}/products/industrial-cameras/standard-cameras-for-industrial-imaging/",
    f"{BASE}/products/industrial-cameras/spectral-cameras/",
    f"{BASE}/products/industrial-cameras/3d-laser-triangulation/",
]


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
            time.sleep(1 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def is_line_scan(model: str) -> bool:
    m = (model or "").upper()
    # MV1-L2048, MV8-L8320-G03-CP, MV1-L...
    if re.search(r"-(?:L)\d", m):  # -L2048
        return True
    if re.search(r"MV\d-L", m):
        return True
    if "LINESCAN" in m or "LINE-SCAN" in m:
        return True
    return False


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    m2 = re.match(r"([A-Z]+\d*)", m)
    pref = m2.group(1) if m2 else "PF"
    # MV0 / MV1 / MV2 / MV3 / MV4 / MV8 / OEM / BL1 / DR0 / HD1
    if pref.startswith("MV"):
        return pref
    if pref.startswith("OEM"):
        return "OEM"
    if pref.startswith("BL"):
        return "Board"
    if pref.startswith("DR"):
        return "DR"
    if pref.startswith("HD"):
        return "HD"
    return pref


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "10gige" in low or "10gig" in low:
        return "10GigE"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "camera link" in low or low in {"cl", "cameralink"}:
        return "CL"
    if "coax" in low or "cxp" in low:
        return "CXP"
    if "usb3" in low:
        return "USB3"
    if "fiber" in low or low in {"fb"}:
        return "Fiber"
    # suffix codes: G2=GigE, CL=CameraLink, GT=10GigE, FB=fiber, LC=...
    return s[:40]


def map_sensor(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    s = raw.strip()
    vendor = None
    if "," in s:
        parts = [p.strip() for p in s.split(",", 1)]
        vendor_guess = parts[0]
        rest = parts[1] if len(parts) > 1 else s
    else:
        vendor_guess = None
        rest = s
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|PYTHON[\w-]+|CMV[\w-]+|"
        r"LUX[\w-]+|A\d{3,4}[A-Z]?|SM5x5|CMV2K[\w-]*|FPA-[\w-]+|SNAKE|"
        r"GL\d+|UV)",
        rest,
        re.I,
    )
    pn = m.group(1) if m else rest.split()[0] if rest else None
    vg = (vendor_guess or "").lower()
    if "photonfocus" in vg:
        vendor = "Photonfocus"
    elif "sony" in vg:
        vendor = "Sony"
    elif "gpixel" in vg:
        vendor = "Gpixel"
    elif "luxima" in vg:
        vendor = "Luxima/Alexima"
    elif "onsemi" in vg or "on semi" in vg or "on semiconductor" in vg:
        vendor = "onsemi"
    elif "cmosis" in vg:
        vendor = "ams/CMOSIS"
    elif "imec" in vg:
        vendor = "imec"
    elif "chunghwa" in vg:
        vendor = "Chunghwa"
    elif "lynred" in vg:
        vendor = "Lynred"
    else:
        vendor = guess_sensor_vendor(pn)
        if not vendor or vendor == "Unknown":
            if pn and re.fullmatch(r"A\d{3,4}[A-Z]?", pn, re.I):
                vendor = "Photonfocus"
    return pn, vendor


def map_color(model: str, sensor_raw: str | None) -> tuple[str | None, str | None]:
    m = (model or "").upper()
    # C after resolution often color: MV0-D1280C-O01 or ...C-C01
    if re.search(r"D\d+C-", m) or re.search(r"\dC-C\d", m) or re.search(r"C-C01", m):
        return "Color", "彩色"
    if "HS0" in m or "HS02" in m or "HS03" in m or "SM5" in (sensor_raw or "").upper():
        return "Multispectral", "多光谱"
    if re.search(r"U-H0|U01|UV", m) or "UV" in (sensor_raw or "").upper():
        return "UV", "UV"
    sr = (sensor_raw or "").upper()
    if "SWIR" in m or "SWIR" in sr or "SNAKE" in sr or "LYNRED" in sr:
        return "SWIR", "SWIR"
    if "FPA-" in sr or "CHUNGHWA" in sr:
        return "SWIR", "SWIR"  # IR FPA on PF finder
    if re.search(r"I-O01|I-C01|\dI-", m):  # NIR enhanced mono letter I
        return "NIR", "NIR"
    # D1024E / D1312 / D2048x1088 etc. (optional letter after digits)
    if re.search(r"D\d+[A-Z]*-", m) or re.search(r"D\d+X\d+-", m):
        return "Mono", "黑白"
    if m.startswith("MV") or m.startswith("OEM") or m.startswith("BL") or m.startswith("DR"):
        return "Mono", "黑白"
    return None, None


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip().replace("″", '"').replace("”", '"')
    if not s.endswith('"') and re.fullmatch(r"[\d./]+", s.replace('"', "")):
        return f'{s}"'
    return s


def product_url_from_row(tr, model: str) -> str | None:
    """Prefer onclick window.location product page over request-form <a>."""
    for td in tr.find_all("td"):
        oc = td.get("onclick") or ""
        m = re.search(r"window\.location\s*=\s*['\"]([^'\"]+)['\"]", oc)
        if m:
            return m.group(1).strip()
    a = tr.find("a", href=True)
    if a and a["href"]:
        href = a["href"]
        if "camerafinder/camera/" in href:
            return href if href.startswith("http") else BASE + href
    slug = (model or "").strip().lower()
    if slug:
        return f"{BASE}/products/camerafinder/camera/{slug}/"
    return FINDER_URL


def parse_finder_tables(html: str, category: str | None = None) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        if not any("product" in h or "choose" in h for h in hdr):
            continue
        if not any("resolution" in h for h in hdr):
            continue

        def col(*names: str) -> int | None:
            for n in names:
                for i, h in enumerate(hdr):
                    if n in h:
                        return i
            return None

        i_prod = col("choose product", "product", "model")
        i_sensor = col("sensor")
        i_opt = col("optical")
        i_res = col("resolution")
        i_mp = col("mega-pixel", "megapixel", "mp")
        i_fps = col("fps")
        i_iface = col("interface")
        if i_prod is None:
            continue

        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_prod:
                continue
            model = cells[i_prod].strip()
            if not model or model.lower() in {"choose product", "product"}:
                continue
            if is_line_scan(model):
                continue

            sensor_raw = cells[i_sensor] if i_sensor is not None and i_sensor < len(cells) else None
            sensor, vendor = map_sensor(sensor_raw)
            res_raw = cells[i_res] if i_res is not None and i_res < len(cells) else None
            res_w = res_h = res_text = None
            if res_raw:
                res_w, res_h, res_text = parse_resolution_hv(
                    res_raw.replace("×", "x").replace("*", "x").replace(",", "")
                )
                if res_w and res_h and res_h <= 4 and res_w >= 512:
                    continue  # line residual
            mp = parse_mp(cells[i_mp]) if i_mp is not None and i_mp < len(cells) else None
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)
            fps_raw = cells[i_fps] if i_fps is not None and i_fps < len(cells) else None
            # skip pps (3D profile rate) as camera fps? still store
            fps = parse_fps(fps_raw)
            iface = map_interface(
                cells[i_iface] if i_iface is not None and i_iface < len(cells) else None
            )
            color, color_zh = map_color(model, sensor_raw)
            optical = map_optical(
                cells[i_opt] if i_opt is not None and i_opt < len(cells) else None
            )

            is_3d = bool(re.search(r"3D\d", model, re.I))
            out.append(
                {
                    "model": model,
                    "brand": "Photonfocus",
                    "series": series_from_model(model),
                    "category": category,
                    "product_name": model,
                    "sensor": sensor,
                    "sensor_raw": sensor_raw,
                    "chip_vendor_guess": vendor,
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": None,
                    "optical_format": optical,
                    "shutter": None,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": fps,
                    "interface": iface,
                    "lens_mount": None,
                    "is_3d": is_3d,
                    "url": product_url_from_row(tr, model),
                    "docs_url": None,
                    "source": "photonfocus.com/camerafinder",
                    "status": "online_finder",
                    "scraped_at": date.today().isoformat(),
                    "remark": "3D triangulation" if is_3d else None,
                }
            )
    return out


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[finder] GET {FINDER_URL}", flush=True)
    r = http_get(FINDER_URL)
    (RAW_DIR / "camerafinder.html").write_text(r.text, encoding="utf-8", errors="ignore")
    rows = parse_finder_tables(r.text, category="Camera Finder")
    print(f"[finder] rows={len(rows)}", flush=True)

    if len(rows) < 20:
        print("[fallback] scraping category pages", flush=True)
        for url in CATEGORY_URLS:
            try:
                rr = http_get(url)
                cat = url.rstrip("/").split("/")[-1]
                (RAW_DIR / f"cat_{cat}.html").write_text(
                    rr.text, encoding="utf-8", errors="ignore"
                )
                part = parse_finder_tables(rr.text, category=cat)
                print(f"  {cat}: {len(part)}", flush=True)
                rows.extend(part)
                time.sleep(0.3)
            except Exception as e:
                print(f"  fail {url}: {e}", flush=True)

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
    jpath = CLEAN_DIR / "photonfocus_cameras.json"
    cpath = CLEAN_DIR / "photonfocus_cameras.csv"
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
                "brand": "Photonfocus",
                "count": len(rows),
                "source": "camerafinder",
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
            write_chips(build_index(with_s), prefix="photonfocus_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类页"),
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
        ("is_3d", "3D三角测量"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Photonfocus面阵"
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
            val = row.get(k)
            if k == "is_3d":
                val = "Y" if val else ""
            cell = ws.cell(ri, c, val)
            cell.border = thin
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows)+1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 32

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Photonfocus — 工业面阵相机（Camera Finder，已排除线扫）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"3D三角测量: {sum(1 for r in rows if r.get('is_3d'))}"
    ws2["A7"] = "数据来源: photonfocus.com/products/camerafinder/"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 10):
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

    out1 = CLEAN_DIR / "photonfocus_cameras.xlsx"
    out2 = DESKTOP / "Photonfocus_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Photonfocus_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Photonfocus area-scan from Camera Finder").parse_args()
    rows = fetch_all()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "photonfocus_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"3d={sum(1 for r in clean if r.get('is_3d'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
