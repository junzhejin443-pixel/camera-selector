"""
Optronis (OPTRONIS) high-speed area-scan adapter — official site.

Sources:
  - Overview table: https://optronis.com/en/machine-vision-2/
  - Series pages + product detail specs / M-C article numbers

Usage:
  python -m scrapers.brands.optronis.adapter
  python -m scrapers.brands.optronis.adapter --include-offline-legacy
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
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://optronis.com"
MV_URL = f"{BASE}/en/machine-vision-2/"
SERIES = [
    f"{BASE}/en/productcategories/cyclone-plus-series/",
    f"{BASE}/en/productcategories/cyclonefiber-series/",
    f"{BASE}/en/productcategories/cyclone-series/",
]
DEFAULT_OFFLINE = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "optronis"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,*/*",
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    }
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
            time.sleep(1 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("CYCLONEPLUS") or m.startswith("CYCLONE-PLUS"):
        return "CyclonePlus"
    if m.startswith("CYCLONEFIBER") or m.startswith("CYCLONE-FIBER"):
        return "CycloneFiber"
    if m.startswith("CYCLONE"):
        return "Cyclone"
    if m.startswith("CP"):
        pref = re.match(r"(CP\d+)", m)
        return pref.group(1) if pref else "CamPerform"
    pref = re.match(r"([A-Z]+)", m)
    return pref.group(1) if pref else "Optronis"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "over-fiber" in low or "overfiber" in low or "cof" in low:
        return "CXP-over-Fiber"
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "camera link" in low or "cameralink" in low:
        return "CL"
    return normalize_interface(s) or s


def map_shutter_from_sensor(sensor_raw: str | None) -> str | None:
    if not sensor_raw:
        return None
    s = sensor_raw.lower()
    if "global" in s or "gl. shutter" in s or "gl shutter" in s:
        return "Global"
    if "rolling" in s:
        return "Rolling"
    return None


def extract_sensor(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    # "GMAX3265" / "LUX160, Global Shutter" / "GSPRINT4521, Gl. Shutter, Grade 1"
    m = re.search(
        r"(GMAX[\w-]+|GSPRINT[\w-]+|GPRINT[\w-]+|LUX[\w-]+|IMX[\w-]+|"
        r"CMV[\w-]+|PYTHON[\w-]+)",
        s,
        re.I,
    )
    if m:
        return m.group(1)
    # strip after comma
    return s.split(",")[0].strip()[:40]


def parse_res_text(raw: str | None) -> tuple[int | None, int | None, str | None]:
    if not raw:
        return None, None, None
    # European: 4,672 x 3,416 or 1.280 x 860 (dot thousands)
    s = raw.replace("pixel", "").replace("Pixel", "")
    s = s.replace("×", "x").replace("*", "x")
    # normalize thousand separators carefully
    # pattern N,NNN x N,NNN or N.NNN x N.NNN
    m = re.search(
        r"([\d.,]+)\s*[x×]\s*([\d.,]+)",
        s,
        re.I,
    )
    if not m:
        return parse_resolution_hv(s)
    a, b = m.group(1), m.group(2)

    def to_int(tok: str) -> int | None:
        tok = tok.strip()
        # 4,672 or 4672
        if re.fullmatch(r"\d{1,3}(,\d{3})+", tok):
            return int(tok.replace(",", ""))
        # 1.280 European thousands (and 3.518 fps elsewhere)
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", tok):
            return int(tok.replace(".", ""))
        # plain or decimal
        if re.fullmatch(r"\d+", tok):
            return int(tok)
        # 2.304 ambiguous - if one decimal group of 3 digits treat as thousands
        if re.fullmatch(r"\d+\.\d{3}", tok):
            return int(tok.replace(".", ""))
        try:
            return int(float(tok.replace(",", "")))
        except ValueError:
            return None

    w, h = to_int(a), to_int(b)
    if w and h:
        return w, h, f"{w}x{h}"
    return parse_resolution_hv(s.replace(",", ""))


def parse_fps_range(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw)
    # "20 .. 284 fps" or "71" or "2,166"
    nums = re.findall(r"[\d.,]+", s.replace(" ", ""))
    vals = []
    for n in nums:
        n2 = n
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", n2) or re.fullmatch(r"\d{1,3}(,\d{3})+", n2):
            n2 = n2.replace(".", "").replace(",", "")
        else:
            n2 = n2.replace(",", "")
        try:
            vals.append(float(n2))
        except ValueError:
            continue
    if not vals:
        return parse_fps(raw)
    # take max as full-resolution max fps
    return max(vals)


def parse_overview_table(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        if not any("model" in h for h in hdr):
            continue
        if not any("resolution" in h or "mpixel" in h for h in hdr):
            continue
        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) < 5:
                continue
            model = cells[0].strip()
            if not model or model.lower() == "model name":
                continue
            out.append(
                {
                    "base_model": model,
                    "mp": parse_mp(cells[1]) if len(cells) > 1 else None,
                    "fps": parse_fps_range(cells[2]) if len(cells) > 2 else None,
                    "sensor": extract_sensor(cells[3]) if len(cells) > 3 else None,
                    "sensor_raw": cells[3] if len(cells) > 3 else None,
                    "pixel_um": parse_pixel_um(cells[4]) if len(cells) > 4 else None,
                    "interface": map_interface(cells[6]) if len(cells) > 6 else map_interface(cells[5] if len(cells) > 5 else None),
                }
            )
    return out


def collect_product_links() -> dict[str, str]:
    """base_model_key → product url (prefer EN)."""
    links: dict[str, str] = {}
    for url in SERIES + [MV_URL]:
        try:
            r = http_get(url)
        except Exception as e:
            print(f"[links] fail {url}: {e}", flush=True)
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if not re.search(r"/(en/)?products?/cyclone", href, re.I):
                continue
            if "optoscope" in href.lower():
                continue
            full = href if href.startswith("http") else BASE + href
            full = full.split("?")[0]
            # slug
            slug = full.rstrip("/").split("/")[-1]
            # normalize key: cycloneplus-65 → CYCLONEPLUS-65
            key = slug.upper().replace("_", "-")
            key = re.sub(r"-GSPRINT\d+.*$", "", key, flags=re.I)
            # also map from link text
            text = a.get_text(" ", strip=True)
            if re.search(r"Cyclone", text, re.I):
                tkey = re.sub(r"\s+", "-", text.strip()).upper()
                links[tkey] = full
            links[key] = full
            # shorter keys without suffix numbers already in slug
            m = re.match(r"(CYCLONE(?:PLUS|FIBER)?-[\w-]+)", key, re.I)
            if m:
                links[m.group(1).upper()] = full
        time.sleep(0.2)
    return links


def match_product_url(base_model: str, links: dict[str, str]) -> str | None:
    m = base_model.strip().upper()
    candidates = [
        m,
        m.replace("CYCLONEPLUS", "CYCLONE-PLUS"),
        m.replace("CYCLONEFIBER", "CYCLONE-FIBER"),
        re.sub(r"[^A-Z0-9]+", "-", m),
    ]
    # slug style
    slug = m.lower().replace(" ", "-")
    for c in candidates:
        if c in links:
            return links[c]
        # fuzzy startswith
        for k, url in links.items():
            if k.startswith(c) or c.startswith(k):
                return url
            if slug in url.lower():
                return url
    # construct common EN path
    slug2 = base_model.lower().replace(" ", "-")
    return f"{BASE}/en/products/{slug2}/"


def parse_detail(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    params: dict[str, str] = {}
    articles: list[tuple[str, str]] = []  # (article, desc)
    full_res: tuple[int | None, int | None, str | None] = (None, None, None)
    full_fps: float | None = None

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        # ROI rate table
        if any("resolution" in h for h in hdr) and any("frame" in h for h in hdr):
            if len(rows) > 1:
                cells = [c.get_text(" ", strip=True) for c in rows[1].find_all(["th", "td"])]
                if len(cells) >= 2:
                    full_res = parse_res_text(cells[0])
                    full_fps = parse_fps_range(cells[1])
            continue
        # article numbers
        if any("article" in h for h in hdr):
            for tr in rows[1:]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if len(cells) >= 2 and cells[0]:
                    articles.append((cells[0].strip(), cells[1].strip()))
            continue
        # component / feature table
        if any("component" in h or "feature" in h for h in hdr) or any(
            "value" in h for h in hdr
        ):
            for tr in rows[1:]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if len(cells) >= 2:
                    params[cells[0]] = cells[1]
            continue
        # generic 2-col
        for tr in rows:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) == 2 and cells[0] and cells[1]:
                params[cells[0]] = cells[1]

    return {
        "params": params,
        "articles": articles,
        "full_res": full_res,
        "full_fps": full_fps,
    }


def pick(params: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in params.items():
            if k.lower() == pk.lower() or k.lower() in pk.lower():
                return pv
    return None


def optical_from_params(params: dict[str, str]) -> str | None:
    diag = pick(params, "Diagonal")
    if diag:
        # "22.56 mm" → keep mm
        return re.sub(r"\s+", " ", diag.strip())
    area = pick(params, "Active area")
    if area:
        return area.strip()
    return None


def build_rows_for_base(
    base: dict[str, Any],
    detail: dict[str, Any],
    url: str | None,
    scraped_at: str,
) -> list[dict[str, Any]]:
    params = detail.get("params") or {}
    articles = detail.get("articles") or []
    res_w, res_h, res_text = detail.get("full_res") or (None, None, None)
    if not res_w:
        res_w, res_h, res_text = parse_res_text(pick(params, "Resolution"))
    fps = detail.get("full_fps") or parse_fps_range(
        pick(params, "Frame rate (full resolution)", "Frame rate")
    )
    if fps is None:
        fps = base.get("fps")
    sensor_raw = pick(params, "Sensor type", "Sensor Type") or base.get("sensor_raw")
    sensor = extract_sensor(sensor_raw) or base.get("sensor")
    shutter = map_shutter_from_sensor(sensor_raw)
    if not shutter:
        shutter = "Global"  # all current Cyclone are GS industrial
    pixel = parse_pixel_um(pick(params, "Pixel distance", "Pixel Size")) or base.get(
        "pixel_um"
    )
    optical = optical_from_params(params)
    iface = map_interface(
        pick(params, "Interface") or base.get("interface")
    ) or base.get("interface")
    mp = base.get("mp")
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    def make(model: str, color: str | None, color_zh: str | None, remark: str | None = None) -> dict[str, Any]:
        return {
            "model": model,
            "brand": "OPTRONIS",
            "series": series_from_model(model),
            "product_name": model,
            "base_model": base.get("base_model"),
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
            "interface": iface if isinstance(iface, str) else map_interface(str(iface) if iface else None),
            "lens_mount": None,
            "url": url,
            "docs_url": None,
            "source": "optronis.com/en/machine-vision+detail",
            "status": "online_detail",
            "scraped_at": scraped_at,
            "remark": remark,
        }

    rows: list[dict[str, Any]] = []
    if articles:
        for art, desc in articles:
            dlow = desc.lower()
            if "mono" in dlow:
                color, color_zh = "Mono", "黑白"
            elif "color" in dlow or "colour" in dlow:
                color, color_zh = "Color", "彩色"
            else:
                # infer from article suffix
                if re.search(r"[-_]M(?:$|[-_])", art.upper()) or art.upper().endswith("-M"):
                    color, color_zh = "Mono", "黑白"
                elif re.search(r"[-_]C(?:$|[-_])", art.upper()) or art.upper().endswith("-C"):
                    color, color_zh = "Color", "彩色"
                else:
                    color, color_zh = None, None
            rows.append(make(art, color, color_zh))
    else:
        # single base model — both mono/color often available
        bm = base["base_model"]
        rows.append(
            make(
                f"{bm}-M",
                "Mono",
                "黑白",
                "详情无 Article 表；按惯例拆分 -M/-C",
            )
        )
        rows.append(
            make(
                f"{bm}-C",
                "Color",
                "彩色",
                "详情无 Article 表；按惯例拆分 -M/-C",
            )
        )
    return rows


def fetch_online() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()

    print(f"[mv] GET {MV_URL}", flush=True)
    r = http_get(MV_URL)
    (RAW_DIR / "machine_vision.html").write_text(r.text, encoding="utf-8", errors="ignore")
    overview = parse_overview_table(r.text)
    print(f"[mv] overview models={len(overview)}", flush=True)

    links = collect_product_links()
    print(f"[links] product urls={len(links)}", flush=True)

    rows: list[dict[str, Any]] = []
    for i, base in enumerate(overview, 1):
        url = match_product_url(base["base_model"], links)
        detail: dict[str, Any] = {
            "params": {},
            "articles": [],
            "full_res": (None, None, None),
            "full_fps": None,
        }
        if url:
            try:
                pr = http_get(url)
                slug = url.rstrip("/").split("/")[-1]
                (RAW_DIR / f"detail_{slug}.html").write_text(
                    pr.text, encoding="utf-8", errors="ignore"
                )
                detail = parse_detail(pr.text)
            except Exception as e:
                print(f"  detail fail {base['base_model']}: {e}", flush=True)
                url = None
        else:
            print(f"  no url for {base['base_model']}", flush=True)

        part = build_rows_for_base(base, detail, url, scraped_at)
        rows.extend(part)
        print(
            f"[{i}/{len(overview)}] {base['base_model']} → {len(part)} skus "
            f"res={part[0].get('res_text') if part else None}",
            flush=True,
        )
        time.sleep(0.35)

    return rows


def load_offline_legacy(xlsx: Path) -> list[dict[str, Any]]:
    """CP70/CP80/CP90 etc. from 0531 if still needed."""
    if not xlsx.is_file():
        return []
    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["总表"]
    it = ws.iter_rows(values_only=True)
    headers = [str(c).strip() if c is not None else "" for c in next(it)]
    idx = {h: i for i, h in enumerate(headers) if h}
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for raw in it:
        brand = raw[idx["品牌"]] if "品牌" in idx else None
        if not brand or str(brand).strip().upper() != "OPTRONIS":
            continue
        model = str(raw[idx["型号"]] or "").strip()
        if not model:
            continue
        # only legacy CP* not cyclone (online covers cyclone)
        if model.upper().startswith("CYCLONE"):
            continue
        res_raw = raw[idx["分辨率"]] if "分辨率" in idx else None
        res_w = res_h = res_text = None
        if res_raw is not None:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        sensor = str(raw[idx["传感器"]] or "").strip() if "传感器" in idx else None
        color_raw = raw[idx["颜色"]] if "颜色" in idx else None
        rows.append(
            {
                "model": model,
                "brand": "OPTRONIS",
                "series": series_from_model(model),
                "product_name": model,
                "base_model": model,
                "sensor": sensor,
                "sensor_raw": sensor,
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(raw[idx["像元大小"]]) if "像元大小" in idx else None,
                "optical_format": fix_optical_format(raw[idx["光学接口"]])
                if "光学接口" in idx
                else None,
                "shutter": normalize_shutter(
                    str(raw[idx["曝光模式"]]).strip()
                    if "曝光模式" in idx and raw[idx["曝光模式"]] is not None
                    else None
                ),
                "color": normalize_color(str(color_raw)) if color_raw else None,
                "color_zh": str(color_raw).strip() if color_raw else None,
                "mp": parse_mp(raw[idx["像素数"]]) if "像素数" in idx else None,
                "fps": parse_fps(raw[idx["帧率"]]) if "帧率" in idx else None,
                "interface": map_interface(
                    str(raw[idx["接口"]]) if "接口" in idx and raw[idx["接口"]] else None
                ),
                "lens_mount": None,
                "url": None,
                "docs_url": None,
                "source": "面阵对比分析表0531.xlsx#总表",
                "status": "offline_legacy_cp",
                "scraped_at": scraped_at,
                "remark": "官网当前目录无 CamPerform/CP 系列；离线补充",
            }
        )
    wb.close()
    print(f"[offline-legacy] {len(rows)}", flush=True)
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
    jpath = CLEAN_DIR / "optronis_cameras.json"
    cpath = CLEAN_DIR / "optronis_cameras.csv"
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
                "brand": "OPTRONIS",
                "count": len(rows),
                "source": rows[0].get("source") if rows else None,
                "scraped_at": rows[0].get("scraped_at") if rows else None,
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
            write_chips(build_index(with_s), prefix="optronis_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("base_model", "基础型号"),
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
    ws.title = "OPTRONIS面阵"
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
    ws.column_dimensions["A"].width = 24

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "OPTRONIS — 高速面阵 Machine Vision（官网 Cyclone 系列）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A7"] = f"有产品页: {sum(1 for r in rows if r.get('url'))}"
    ws2["A8"] = "数据来源: optronis.com machine-vision + product details"
    ws2["A10"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "optronis_cameras.xlsx"
    out2 = DESKTOP / "OPTRONIS_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "OPTRONIS_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Optronis area-scan from official site")
    ap.add_argument(
        "--include-offline-legacy",
        action="store_true",
        help="Also import CP70/CP80/CP90 etc. from 0531 (not on current website)",
    )
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE)
    args = ap.parse_args()

    rows = fetch_online()
    if args.include_offline_legacy:
        rows.extend(load_offline_legacy(args.xlsx))

    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "optronis_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] shutter", Counter(r.get("shutter") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
