"""
鑫图光电 Tucsen area-scan scientific camera adapter.

Source: https://www.tucsen.net product pages (li.pg_specifica_item).

Usage:
  python -m scrapers.brands.tucsen.adapter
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

BASE = "https://www.tucsen.net"
RAW_DIR = _ROOT / "storage" / "raw" / "tucsen"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

PRODUCT_RE = re.compile(
    r"tucsen\.net/(dhyana|truechrome|michrome|fluo|scmos-|gt-|apex|litrus)",
    re.I,
)
SKIP_URL = re.compile(r"tdi|software|learning|faqs|contact|about|job|markets|upload|\.pdf|\.rar|/page/", re.I)


def http_get(url: str, tries: int = 4, timeout: int = 50) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout, allow_redirects=True)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.7 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def discover_urls() -> list[str]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    found: set[str] = set()
    hubs = [
        f"{BASE}/products/",
        f"{BASE}/high-sensitivity-products/",
        f"{BASE}/cooled-cmos/",
        f"{BASE}/products-selector/",
    ] + [f"{BASE}/products-selector/page/{i}/" for i in range(2, 6)]

    for u in hubs:
        try:
            r = http_get(u)
        except Exception as e:
            print(f"[discover] fail {u}: {e}", flush=True)
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[-50:]
        (RAW_DIR / f"hub_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"]).split("?")[0].rstrip("/") + "/"
            if SKIP_URL.search(full):
                continue
            if PRODUCT_RE.search(full):
                found.add(full)
        print(f"[discover] {u} total={len(found)}", flush=True)
        time.sleep(0.2)

    urls = sorted(found)
    (RAW_DIR / "product_urls.json").write_text(
        json.dumps(urls, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[discover] {len(urls)} products", flush=True)
    return urls


def parse_specs(soup: BeautifulSoup) -> dict[str, str]:
    specs: dict[str, str] = {}
    for li in soup.select("li.pg_specifica_item"):
        t = li.get_text(" ", strip=True)
        if ":" in t or "：" in t:
            t = t.replace("：", ":")
            k, v = t.split(":", 1)
            k, v = k.strip(), v.strip()
            if k and v and k not in {"备注"}:
                specs[k] = v
    # fallback: lines like 分辨率:\n2048
    if len(specs) < 3:
        text = soup.get_text("\n", strip=True)
        # 技术参数 block
        m = re.search(r"技术参数\s*[>]?\s*(.+?)(?:应用方向|资源下载|相关产品|下载\s*>)", text, re.S)
        block = m.group(1) if m else text
        keys = [
            "型号",
            "芯片类型",
            "传感器类型",
            "峰值量子效率",
            "彩色 / 黑白",
            "彩色/黑白",
            "对角线尺寸",
            "有效面积",
            "分辨率",
            "像素大小",
            "像素尺寸",
            "位深",
            "全分辨率帧率",
            "帧率",
            "读出噪声",
            "快门类型",
            "数据接口",
            "光学接口",
            "制冷方式",
            "电源",
        ]
        for k in keys:
            m2 = re.search(rf"{re.escape(k)}\s*[:：]?\s*\n?\s*([^\n]+)", block)
            if m2 and k not in specs:
                val = m2.group(1).strip()
                if val and val not in {">", "显示更多"}:
                    specs[k] = val
    return specs


def pick(specs: dict[str, str], *names: str) -> str | None:
    for n in names:
        if n in specs:
            return specs[n]
        for k, v in specs.items():
            if n in k:
                return v
    return None


def series_from_model(model: str) -> str:
    m = (model or "").strip()
    if re.search(r"Dhyana", m, re.I):
        return "Dhyana"
    if re.search(r"TrueChrome", m, re.I):
        return "TrueChrome"
    if re.search(r"MIchrome|Michrome", m, re.I):
        return "MIchrome"
    if re.search(r"\bGT[-\s]?\d", m, re.I):
        return "GT"
    if re.search(r"Fluo", m, re.I):
        return "Fluo"
    return "Tucsen"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    parts: list[str] = []
    low = raw.lower().replace(" ", "")
    if "cameralink" in low or "camera link" in raw.lower() or re.search(r"(?<![a-z])cl(?![a-z0-9])", low):
        parts.append("CL")
    if "cxp12" in low or "cxp-12" in low or "cxp 12" in raw.lower():
        parts.append("CXP-12")
    elif "coaxpress" in low or "cxp" in low:
        parts.append("CXP")
    if "10gige" in low or "10g" in low:
        parts.append("10GigE")
    if ("gige" in low or "千兆" in raw) and "10gige" not in low:
        parts.append("GigE")
    if "usb3.2" in low:
        parts.append("USB3.2")
    elif "usb3" in low or "usb 3" in raw.lower():
        parts.append("USB3")
    if "usb2" in low or "usb 2" in raw.lower():
        parts.append("USB2")
    if "wifi" in low or "wi-fi" in low:
        parts.append("WiFi")
    if "hdmi" in low:
        parts.append("HDMI")
    if "pcie" in low:
        parts.append("PCIe")
    if "cof" in low or "100g" in low:
        parts.append("COF")
    if not parts:
        return raw.strip()[:48]
    return " / ".join(dict.fromkeys(parts))


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    blob = f"{raw or ''} {model or ''}"
    if re.search(r"黑白|Mono|Monochrome", blob, re.I):
        if re.search(r"彩色|Color", blob, re.I) and "黑白" in blob:
            return "Mono/Color", "黑白/彩色"
        return "Mono", "黑白"
    if re.search(r"彩色|Color|Colour", blob, re.I):
        return "Color", "彩色"
    # TrueChrome / MIchrome usually color
    if re.search(r"TrueChrome|MIchrome|Michrome|4K|PDAF|Metrics", model or "", re.I):
        return "Color", "彩色"
    return "Mono", "黑白"


def map_shutter(raw: str | None) -> str | None:
    if not raw:
        return None
    if re.search(r"卷帘.*全局|全局.*卷帘|Rolling.*Global|Global.*Rolling", raw, re.I):
        return "Global & Rolling"
    if re.search(r"全局重置|全局|Global", raw, re.I):
        if "卷帘" in raw or "Rolling" in raw:
            return "Global & Rolling"
        return "Global"
    if re.search(r"卷帘|Rolling", raw, re.I):
        return "Rolling"
    return normalize_shutter(raw)


def parse_sensor(specs: dict[str, str], page_text: str) -> tuple[str | None, str | None, str | None]:
    chip_type = pick(specs, "芯片类型", "传感器类型")
    # body often mentions GSENSE2020
    m = re.search(
        r"(GSENSE\s*\d+[A-Z0-9-]*|GMAX\d+[\w-]*|IMX\d{3,}[A-Z0-9-]*|"
        r"CMV\d+[\w-]*|AR0\d{2,}[\w-]*)",
        page_text + " " + " ".join(specs.values()),
        re.I,
    )
    pn = None
    if m:
        pn = re.sub(r"\s+", "", m.group(1)).upper()
        pn = pn.replace("GSENSE", "GSENSE") if pn.startswith("GSENSE") else pn
        # fix GSENSE400BSI style
        if pn.startswith("GSENSE"):
            pn = "GSENSE" + pn[6:]
    vendor = guess_sensor_vendor(pn) if pn else None
    if not vendor and chip_type and "sCMOS" in chip_type:
        if pn and "GSENSE" in pn.upper():
            vendor = "Gpixel"
    return pn, vendor, chip_type


def category_from(model: str, url: str) -> str:
    blob = f"{model} {url}".lower()
    if "truechrome" in blob or "michrome" in blob:
        return "Microscopy"
    if "dhyana" in blob or "scmos" in blob:
        return "Scientific sCMOS"
    if re.search(r"/gt-", blob):
        return "CMOS"
    return "Scientific"


def build_row(specs: dict[str, str], url: str, html: str, soup: BeautifulSoup) -> dict[str, Any] | None:
    model = pick(specs, "型号")
    if not model:
        h1 = soup.find("h1")
        title = soup.title.get_text(strip=True) if soup.title else ""
        if h1:
            model = h1.get_text(" ", strip=True)
            model = re.sub(r"sCMOS相机[丨|].*", "", model).strip()
            m = re.search(r"(Dhyana[^\s,，/]*|TrueChrome[^\s,，/]*|MIchrome[^\s,，/]*|GT[-\s]?\d[^\s]*)", model, re.I)
            if m:
                model = m.group(1).strip()
        if not model or len(model) > 60:
            m = re.search(r"(Dhyana[\w\s.\-]+|TrueChrome[\w\s.\-]+|MIchrome[\w\s.\-]+)", title, re.I)
            model = m.group(1).strip() if m else url.rstrip("/").split("/")[-1]
    model = re.sub(r"\s+", " ", model).strip()
    if re.search(r"TDI", model, re.I):
        return None

    res_raw = pick(specs, "分辨率")
    pixel_raw = pick(specs, "像素大小", "像素尺寸", "像元尺寸")
    # some TrueChrome/MIchrome pages swap 分辨率/像素尺寸 labels
    if res_raw and re.search(r"μm|um|µm", res_raw, re.I) and pixel_raw and re.search(
        r"\d{3,5}\s*\(?\s*H|\d{3,5}\s*[x×]", pixel_raw, re.I
    ):
        res_raw, pixel_raw = pixel_raw, res_raw

    res_w = res_h = res_text = None
    if res_raw and not re.search(r"μm|um|µm", res_raw, re.I):
        # 2048 (H) x 1152 (V) or 6MP, 3072 (H) x 2048 (V)
        m = re.search(r"(\d{3,5})\s*\(?\s*H\s*\)?\s*[x×*]\s*(\d{3,5})\s*\(?\s*V\s*\)?", res_raw, re.I)
        if m:
            res_w, res_h = int(m.group(1)), int(m.group(2))
            res_text = f"{res_w}x{res_h}"
        else:
            m2 = re.search(r"(\d{3,5})\s*[x×*]\s*(\d{3,5})", res_raw)
            if m2:
                res_w, res_h = int(m2.group(1)), int(m2.group(2))
                res_text = f"{res_w}x{res_h}"
            else:
                res_w, res_h, res_text = parse_resolution_hv(
                    res_raw.replace("×", "x").replace("*", "x")
                )
                if res_w and res_w < 64:
                    res_w = res_h = res_text = None

    fps_raw = pick(specs, "全分辨率帧率", "帧率")
    fps = parse_fps(fps_raw)

    pixel_um = None
    if pixel_raw:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:μm|um|µm)", pixel_raw, re.I)
        if m:
            pixel_um = float(m.group(1))
        else:
            pixel_um = parse_pixel_um(pixel_raw)

    mp = None
    if res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    # "6MP, 3072..." or "80 fps @ 2.3MP"
    for blob in (res_raw, fps_raw, pixel_raw):
        if blob and not mp:
            m = re.search(r"([\d.]+)\s*MP", blob, re.I)
            if m:
                mp = parse_mp(m.group(0))

    interface = map_interface(pick(specs, "数据接口", "接口"))
    shutter = map_shutter(pick(specs, "快门类型"))
    color, color_zh = map_color(pick(specs, "彩色 / 黑白", "彩色/黑白"), model)
    sensor, vendor, sensor_raw = parse_sensor(specs, html)
    optical = pick(specs, "对角线尺寸")
    area = pick(specs, "有效面积")
    if area and not optical:
        optical = area
    lens = pick(specs, "光学接口")
    if lens:
        lens = lens.replace("C-mount", "C-mount").strip()

    # docs pdf
    docs_url = None
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(" ", strip=True)
        if ".pdf" in href.lower() and re.search(r"规格|规格书|datasheet|spec", text + href, re.I):
            docs_url = urljoin(url, href)
            break

    qe = pick(specs, "峰值量子效率")
    rn = pick(specs, "读出噪声")
    cool = pick(specs, "制冷方式")
    remarks = []
    if qe:
        remarks.append(f"QE={qe}")
    if rn:
        remarks.append(f"read_noise={rn}")
    if cool:
        remarks.append(f"cooling={cool}")
    bit = pick(specs, "位深")
    if bit:
        remarks.append(f"bit={bit}")

    return {
        "model": model,
        "brand": "鑫图",
        "brand_en": "Tucsen",
        "series": series_from_model(model),
        "category": category_from(model, url),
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
        "interface": interface,
        "lens_mount": lens,
        "url": url,
        "docs_url": docs_url,
        "source": "tucsen.net product page",
        "status": "online",
        "scraped_at": date.today().isoformat(),
        "remark": "; ".join(remarks) if remarks else None,
    }


def fetch_all(*, use_cache: bool = True) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    urls = discover_urls()
    rows: list[dict[str, Any]] = []
    for i, url in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}] {url}", flush=True)
        slug = url.rstrip("/").split("/")[-1]
        cache = RAW_DIR / f"detail_{slug}.html"
        html: str | None = None
        if use_cache and cache.exists() and cache.stat().st_size > 2000:
            html = cache.read_text(encoding="utf-8", errors="replace")
            print("  (cache)", flush=True)
        else:
            try:
                r = http_get(url)
            except Exception as e:
                print(f"  fail {e}", flush=True)
                continue
            html = r.text
            cache.write_text(html, encoding="utf-8", errors="replace")
            time.sleep(0.25)
        soup = BeautifulSoup(html, "html.parser")
        specs = parse_specs(soup)
        row = build_row(specs, url, html, soup)
        if not row:
            print("  skip", flush=True)
            continue
        print(
            f"  model={row['model']!r} res={row.get('res_text')} fps={row.get('fps')} "
            f"iface={row.get('interface')} sensor={row.get('sensor')}",
            flush=True,
        )
        rows.append(row)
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
        score = lambda x: sum(1 for k in ("res_w", "fps", "sensor", "interface", "pixel_um") if x.get(k))
        if score(r) > score(prev):
            best[key] = r
    out = list(best.values())
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "tucsen_cameras.json"
    cpath = CLEAN_DIR / "tucsen_cameras.csv"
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
                "brand": "Tucsen",
                "count": len(rows),
                "source": "tucsen.net",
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
            write_chips(build_index(with_s), prefix="tucsen_sensors")
        else:
            print("[chip] no chip PN", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("brand_en", "品牌英文"),
        ("series", "系列"),
        ("category", "分类"),
        ("sensor", "传感器"),
        ("sensor_raw", "传感器类型"),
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
        ("docs_url", "规格书"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "鑫图面阵"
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
    ws.column_dimensions["U"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "鑫图光电 Tucsen — 科学/显微面阵（已排除 TDI 线扫）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: tucsen.net product specifica"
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

    out1 = CLEAN_DIR / "tucsen_cameras.xlsx"
    out2 = DESKTOP / "鑫图_Tucsen_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "鑫图_Tucsen_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Tucsen 鑫图 area-scan cameras").parse_args()
    rows = fetch_all()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "tucsen_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
