"""
Teledyne Lumenera industrial area-scan adapter.

Brand is often misspelled "LUMENERE". Official: Teledyne Lumenera under
Teledyne Vision Solutions.

Sources:
  - https://www.teledynevisionsolutions.com/products/lt-series-usb3/
  - https://www.teledynevisionsolutions.com/products/lt-series-board-level/

Product tables: Model, MP, FPS, Pixel Size, Spectrum, Sensor, Status

Usage:
  python -m scrapers.brands.lumenera.adapter
  python -m scrapers.brands.lumenera.adapter --include-discontinued
  python -m scrapers.brands.lumenera.adapter --from-cache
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
from urllib.parse import urljoin, quote

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_fps, parse_mp, parse_pixel_um  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.teledynevisionsolutions.com"
SERIES_PAGES = [
    {
        "url": f"{BASE}/products/lt-series-usb3/",
        "series": "LT-USB3",
        "form": "enclosed",
        "interface": "USB3",
    },
    {
        "url": f"{BASE}/products/lt-series-board-level/",
        "series": "LT-Board",
        "form": "board",
        "interface": "USB3",
    },
]

RAW_DIR = _ROOT / "storage" / "raw" / "lumenera"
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

# Known HxV for sensors appearing on Lumenera LT list (when page omits resolution)
SENSOR_RES: dict[str, tuple[int, int]] = {
    "IMX432": (1608, 1104),
    "IMX430": (1624, 1240),
    "IMX327": (1920, 1080),
    "IMX392": (1920, 1200),
    "IMX265": (2048, 1536),
    "IMX252": (2048, 1536),
    "IMX264": (2448, 2048),
    "IMX250": (2448, 2048),
    "IMX428": (3208, 2200),
    "IMX334": (3840, 2160),
    "IMX304": (4096, 3000),
    "IMX267": (4096, 2160),
    "IMX255": (4096, 2160),
    "IMX253": (4096, 3000),
    "IMX367": (5472, 3672),
    "IMX387": (5472, 3084),
    "IMX183": (5472, 3648),
    "IMX342": (6464, 4852),
    "ICX834": (4240, 2832),
    "ICX674": (1936, 1456),
    "ICX694": (2752, 2200),
    "ICX814": (3384, 2704),
    "CMV2000": (2048, 1088),
    "CMV4000": (2048, 2048),
}

MODEL_RE = re.compile(r"\b((?:LT|Lt)-[A-Z0-9\-]+)\b", re.I)


def http_get(url: str, tries: int = 4, timeout: int = 55) -> requests.Response | None:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200 and len(r.content) > 1000:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(0.4 + i * 0.3)
    print(f"[warn] GET fail {url}: {last}", flush=True)
    return None


def clean_model(product_cell: str) -> str | None:
    """'LT-C1610 LT-C1610' or 'Lt245 LT-M2450' → primary model token."""
    text = re.sub(r"\s+", " ", product_cell or "").strip()
    # Prefer formal LT-M#### / LT-C#### / LT-M####B
    formal = re.findall(r"\bLT-[MC]\d{3,5}B?\b", text, re.I)
    if formal:
        # last formal is usually canonical
        return formal[-1].upper().replace("LT-", "LT-")
    # legacy LT1245RM / Lt225 / LT225M-NIR
    leg = re.findall(r"\bLT\d{3,4}[A-Z]{0,3}(?:-NIR)?\b", text, re.I)
    if leg:
        return leg[-1].upper()
    m = MODEL_RE.search(text)
    if m:
        return m.group(1).upper()
    return None


def clean_sensor(raw: str | None) -> tuple[str | None, str | None, str | None]:
    if not raw:
        return None, None, None
    text = re.sub(r"\s+", " ", raw).strip()
    m = re.search(
        r"((?:Sony\s+)?IMX\d+[A-Z0-9]*|(?:Sony\s+)?ICX\d+|"
        r"(?:AMS\s+)?CMV\d+(?:\s*NIR)?|PYTHON\s*\d+)",
        text,
        re.I,
    )
    code = None
    if m:
        code = re.sub(r"^(?:Sony|AMS)\s+", "", m.group(1), flags=re.I)
        code = re.sub(r"\s+", "", code)
        if code.upper().endswith("NIR"):
            code = re.sub(r"NIR$", "", code, flags=re.I) + " NIR"
    vendor = guess_sensor_vendor(code or text)
    if vendor in (None, "Unknown") and re.search(r"ams|cmv", text, re.I):
        vendor = "ams/CMOSIS"
    return code, text, vendor


def map_color(spectrum: str | None, model: str | None = None) -> tuple[str | None, str | None]:
    blob = f"{spectrum or ''} {model or ''}".lower()
    if "nir" in blob:
        return "NIR", "NIR"
    if "mono" in blob or re.search(r"-m\d|lt\d+rm|lt-m", blob):
        if "color" not in blob and "colour" not in blob:
            return "Mono", "黑白"
    if "color" in blob or "colour" in blob or re.search(r"-c\d|lt\d+rc|lt-c", blob):
        return "Color", "彩色"
    # model letter
    mu = (model or "").upper()
    if re.search(r"LT-M\d|LT\d+RM", mu):
        return "Mono", "黑白"
    if re.search(r"LT-C\d|LT\d+RC", mu):
        return "Color", "彩色"
    return None, None


def map_status(status_cell: str | None) -> tuple[str, str | None]:
    s = (status_cell or "").lower()
    if "discontinued" in s:
        return "discontinued", "Discontinued"
    if "nrnd" in s:
        return "nrnd", "NRND"
    if "production" in s:
        return "production", "In Production"
    return "unknown", (status_cell or "").strip() or None


def resolve_res(sensor_code: str | None, mp: float | None) -> tuple[int | None, int | None, str | None]:
    if not sensor_code:
        return None, None, None
    key = sensor_code.upper().replace(" ", "")
    key = re.sub(r"NIR$", "", key)
    for k, (w, h) in SENSOR_RES.items():
        if k in key or key.startswith(k):
            return w, h, f"{w}x{h}"
    return None, None, None


def map_shutter(sensor_code: str | None, sensor_raw: str | None = None) -> str | None:
    blob = f"{sensor_code or ''} {sensor_raw or ''}".upper()
    # STARVIS rolling (IMX183, IMX327, IMX334); Pregius global
    if re.search(r"IMX(183|327|334)", blob):
        return "Rolling"
    if re.search(r"IMX(250|252|253|255|264|265|267|304|342|367|387|392|428|430|432)", blob):
        return "Global"
    if "ICX" in blob:
        return "Global"  # CCD progressive typically global-ish
    if "CMV" in blob:
        return "Global"
    return None


def parse_product_table(
    html: str,
    *,
    page_url: str,
    series: str,
    form: str,
    interface: str,
    include_discontinued: bool,
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    today = date.today().isoformat()
    out: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        rows_raw = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows_raw.append(cells)
        if len(rows_raw) < 2:
            continue
        header = [h.lower() for h in rows_raw[0]]
        if not any("product" in h for h in header):
            continue
        if not any("sensor" in h or "mp" == h.strip() for h in header):
            continue

        def col(*names: str) -> int | None:
            for i, h in enumerate(header):
                for n in names:
                    if n in h:
                        return i
            return None

        i_prod = col("product")
        i_mp = col("mp")
        i_fps = col("fps")
        i_pix = col("pixel")
        i_spec = col("spectrum")
        i_sensor = col("sensor")
        i_status = col("status")
        if i_prod is None:
            continue

        for cells in rows_raw[1:]:
            def g(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip()
                return v or None

            prod = g(i_prod) or ""
            model = clean_model(prod)
            if not model:
                continue

            status_key, status_label = map_status(g(i_status))
            if status_key == "discontinued" and not include_discontinued:
                continue

            sensor, sensor_raw, vendor = clean_sensor(g(i_sensor))
            mp = parse_mp(g(i_mp) or "")
            fps = parse_fps(g(i_fps))
            pixel = parse_pixel_um((g(i_pix) or "") + " um")
            color, color_zh = map_color(g(i_spec), model)
            res_w, res_h, res_text = resolve_res(sensor, mp)
            if mp is None and res_w and res_h:
                mp = round(res_w * res_h / 1e6, 2)
            shutter = map_shutter(sensor, sensor_raw)

            # product deep link
            url = page_url
            if model:
                url = f"{page_url.rstrip('/')}/?model={quote(model)}&vertical=machine%20vision&segment=iis"

            remarks = []
            if form == "board":
                remarks.append("board-level")
            if status_key == "nrnd":
                remarks.append("NRND")
            if status_key == "discontinued":
                remarks.append("Discontinued")
            if res_w is None:
                remarks.append("res_from_sensor_lookup=no")

            out.append(
                {
                    "model": model,
                    "brand": "Lumenera",
                    "series": series,
                    "category": form,
                    "product_name": prod.split()[0] if prod else model,
                    "sensor": sensor.split()[0] if sensor and " " in sensor and "NIR" not in sensor else sensor,
                    "sensor_raw": sensor_raw,
                    "chip_vendor_guess": vendor,
                    "res_w": res_w,
                    "res_h": res_h,
                    "res_text": res_text,
                    "pixel_um": pixel,
                    "optical_format": None,
                    "shutter": shutter,
                    "color": color,
                    "color_zh": color_zh,
                    "mp": mp,
                    "fps": fps,
                    "interface": interface,
                    "lens_mount": None,
                    "lifecycle": status_label,
                    "url": url,
                    "status": "online_list",
                    "source": "teledynevisionsolutions.com LT series tables",
                    "scraped_at": today,
                    "remark": "; ".join(remarks) if remarks else None,
                }
            )
        if out:
            break
    return out


def fetch_all(
    from_cache: bool = False,
    include_discontinued: bool = False,
    delay: float = 0.2,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for sp in SERIES_PAGES:
        slug = sp["series"].lower().replace("-", "_")
        cache = RAW_DIR / f"series_{slug}.html"
        html = None
        if from_cache and cache.exists() and cache.stat().st_size > 2000:
            html = cache.read_text(encoding="utf-8", errors="replace")
            print(f"[cache] {sp['series']}", flush=True)
        else:
            print(f"[GET] {sp['url']}", flush=True)
            r = http_get(sp["url"])
            if not r:
                continue
            html = r.text
            cache.write_text(html, encoding="utf-8", errors="replace")
            if delay:
                time.sleep(delay)
        part = parse_product_table(
            html,
            page_url=sp["url"],
            series=sp["series"],
            form=sp["form"],
            interface=sp["interface"],
            include_discontinued=include_discontinued,
        )
        print(f"  {sp['series']}: {len(part)}", flush=True)
        rows.extend(part)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        # board vs enclosed are different SKUs (…B suffix)
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in ("res_w", "sensor", "fps", "interface", "color", "mp", "pixel_um")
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
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))
    jpath = CLEAN_DIR / "lumenera_cameras.json"
    cpath = CLEAN_DIR / "lumenera_cameras.csv"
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
                "brand": "Lumenera",
                "count": len(rows),
                "source": "teledynevisionsolutions.com LT series tables",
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
            write_chips(build_index(with_s), prefix="lumenera_sensors")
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
        ("lifecycle", "生命周期"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Lumenera面阵"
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["V"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Teledyne Lumenera — 工业面阵相机（LT USB3 + Board Level）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "数据来源: teledynevisionsolutions.com (LT Series product tables)"
    ws2["A8"] = "说明: 官网列表无 H×V，分辨率由传感器型号对照表回填；Phase1 默认排除 Discontinued"
    ws2["A10"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G10"] = "生命周期"
    for i, (k, v) in enumerate(Counter(r.get("lifecycle") for r in rows).most_common(), 11):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "lumenera_cameras.xlsx"
    out2 = DESKTOP / "Lumenera_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Lumenera_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Lumenera area-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument(
        "--include-discontinued",
        action="store_true",
        help="include Discontinued legacy rows (default: skip)",
    )
    ap.add_argument("--delay", type=float, default=0.2)
    args = ap.parse_args()

    rows = fetch_all(
        from_cache=args.from_cache,
        include_discontinued=args.include_discontinued,
        delay=args.delay,
    )
    rows = dedupe(rows)
    print(
        f"[stats] n={len(rows)} "
        f"res={sum(1 for r in rows if r.get('res_w'))} "
        f"sensor={sum(1 for r in rows if r.get('sensor'))} "
        f"iface={sum(1 for r in rows if r.get('interface'))} "
        f"fps={sum(1 for r in rows if r.get('fps') is not None)} "
        f"color={sum(1 for r in rows if r.get('color'))}",
        flush=True,
    )
    print("[series]", Counter(r.get("series") for r in rows).most_common(), flush=True)
    print("[lifecycle]", Counter(r.get("lifecycle") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
