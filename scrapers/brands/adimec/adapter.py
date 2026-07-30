"""
Teledyne Adimec (ADIMEC) machine-vision area-scan adapter — official site.

Sources:
  - https://www.adimec.com/cameras/camera-portfolio/  (catalog table)
  - Series pages: Sapphire / Quartz / Diamond / UV / SWIR (spec tables)

Usage:
  python -m scrapers.brands.adimec.adapter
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
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.adimec.com"
PORTFOLIO = f"{BASE}/cameras/camera-portfolio/"
SERIES_PAGES = [
    (
        "Sapphire",
        f"{BASE}/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/sapphire-series/",
    ),
    (
        "Quartz",
        f"{BASE}/cameras/machine-vision-cameras/quartz-series/",
    ),
    (
        "Diamond",
        f"{BASE}/cameras/machine-vision-cameras/diamond-series-for-display-inspection/",
    ),
    (
        "Diamond UV",
        f"{BASE}/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/diamond-uv-series/",
    ),
    (
        "Diamond SWIR",
        f"{BASE}/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/diamond-swir-series/",
    ),
]

RAW_DIR = _ROOT / "storage" / "raw" / "adimec"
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


def series_from_model(model: str, family: str | None = None) -> str:
    m = (model or "").upper().strip()
    if m.startswith("QS"):
        return "Qs"
    if m.startswith("Q"):
        return "Quartz"
    if m.startswith("S"):
        return "Sapphire"
    if m.startswith("D"):
        return "Diamond"
    if m.startswith("N"):
        return "Norite"
    return family or "Adimec"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "camera link" in low or low in {"cl", "cameralink"}:
        return "CL"
    if "10gig" in low or "10gige" in low:
        return "10GigE"
    if "gige" in low or "gigabit" in low:
        return "GigE"
    if "usb3" in low:
        return "USB3"
    # "CL/CXP" dual
    if "/" in s:
        parts = [map_interface(p) for p in re.split(r"[/|]", s)]
        parts = [p for p in parts if p]
        if parts:
            return "/".join(dict.fromkeys(parts))
    return s[:40]


def map_sensor(raw: str | None) -> str | None:
    if not raw:
        return None
    s = re.sub(r"^(SONY|Sony)\s+", "", raw.strip())
    m = re.search(
        r"(IMX[\w-]+|GMAX[\w-]+|GSPRINT[\w-]+|CMV[\w-]+|PYTHON[\w-]+|"
        r"VITA[\w-]+|SCD[\w\s]+|Cardinal[\w\s]*)",
        s,
        re.I,
    )
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    return s[:40]


def map_color_field(raw: str | None) -> tuple[str | None, str | None, bool]:
    """Return color, color_zh, expand_mc (True if Mono/Color both)."""
    if not raw:
        return None, None, False
    s = raw.strip()
    low = s.lower()
    if "swir" in low:
        return "SWIR", "SWIR", False
    if re.search(r"\buv\b", low):
        return "UV", "UV", False
    if "nir" in low and "mono" not in low and "color" not in low:
        return "NIR", "NIR", False
    if "mono" in low and "color" in low:
        return "Mono or Color", "彩色/黑白", True
    if "mono" in low:
        return "Mono", "黑白", False
    if "color" in low or "colour" in low:
        return "Color", "彩色", False
    return s, s, False


def base_model_key(name: str) -> str:
    """Normalize 'Q-4A180 CL/CXP' → 'Q-4A180'."""
    s = name.strip()
    # drop interface suffixes
    s = re.sub(
        r"\s+(CL|CXP|CXP-?\d*|GigE|USB|PA|SA|T\d*)(\s*/\s*(CL|CXP|CXP-?\d*))*$",
        "",
        s,
        flags=re.I,
    )
    s = re.sub(r"\s+", " ", s).strip()
    # also Q-4A180CL style
    s = re.sub(r"(CL|CXP)$", "", s, flags=re.I).strip()
    return s


def parse_portfolio(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        if not any("camera" in h for h in hdr):
            continue
        if not any("market" in h or "interface" in h for h in hdr):
            continue
        # map columns
        def col(*names: str) -> int | None:
            for i, h in enumerate(hdr):
                for n in names:
                    if n in h:
                        return i
            return None

        i_cam = col("camera")
        i_mp = col("resolution", "mpx", "mp")
        i_sensor = col("sensor type", "sensor")
        i_fps = col("speed", "fps")
        i_iface = col("interface")
        i_market = col("market")
        if i_cam is None:
            continue
        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_cam:
                continue
            cam = cells[i_cam].strip()
            if not cam or cam.lower() == "cameras":
                continue
            market = cells[i_market] if i_market is not None and i_market < len(cells) else ""
            if market and "machine vision" not in market.lower() and market.strip():
                # skip security/healthcare unless empty
                if any(k in market.lower() for k in ("security", "healthcare", "medical", "defense")):
                    continue
            a = tr.find("a")
            url = a["href"] if a and a.has_attr("href") else None
            if url and url.startswith("/"):
                url = BASE + url

            mp = parse_mp(cells[i_mp]) if i_mp is not None and i_mp < len(cells) else None
            sensor_raw = cells[i_sensor] if i_sensor is not None and i_sensor < len(cells) else None
            fps = parse_fps(cells[i_fps]) if i_fps is not None and i_fps < len(cells) else None
            iface = cells[i_iface] if i_iface is not None and i_iface < len(cells) else None

            out.append(
                {
                    "portfolio_name": cam,
                    "base_model": base_model_key(cam),
                    "mp": mp,
                    "sensor": map_sensor(sensor_raw),
                    "sensor_raw": sensor_raw,
                    "fps": fps,
                    "interface": map_interface(iface),
                    "interface_raw": iface,
                    "market": market or "Machine Vision",
                    "url": url,
                }
            )
    return out


def parse_series_tables(html: str, family: str) -> dict[str, dict[str, Any]]:
    """base_model → enriched fields from series comparison tables."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, dict[str, Any]] = {}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        if not any("camera" in h for h in hdr):
            continue
        if not any("resolution" in h or "pixel" in h for h in hdr):
            continue

        def col(*names: str) -> int | None:
            # prefer exact header match, then substring
            for n in names:
                for i, h in enumerate(hdr):
                    if h == n:
                        return i
            for n in names:
                for i, h in enumerate(hdr):
                    if n in h and h != "sensor type":
                        return i
            return None

        i_cam = col("cameras", "camera")
        i_mp = col("mp", "mpx")
        i_pix = col("pixel size")
        i_res = col("resolution")
        i_fps = col("max fps", "max framerate")
        i_sensor = col("sensor")
        i_stype = col("sensor type")
        i_iface = col("interface")
        i_status = col("status")
        if i_cam is None:
            continue

        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) <= i_cam:
                continue
            cam = cells[i_cam].strip()
            if not cam:
                continue
            status = cells[i_status] if i_status is not None and i_status < len(cells) else ""
            if status and re.search(r"discontinu|obsolete|end of life", status, re.I):
                continue

            key = base_model_key(cam)
            res_w = res_h = res_text = None
            if i_res is not None and i_res < len(cells):
                res_w, res_h, res_text = parse_resolution_hv(
                    cells[i_res].replace("×", "x").replace("*", "x").replace(",", "")
                )
            stype = cells[i_stype] if i_stype is not None and i_stype < len(cells) else None
            sensor_cell = cells[i_sensor] if i_sensor is not None and i_sensor < len(cells) else None
            # series tables: Sensor = GMAX..., Sensor type = Mono/Color
            if sensor_cell and re.search(r"mono|color|swir|\buv\b", sensor_cell, re.I) and stype:
                color_field = sensor_cell
                sensor_name = stype
            else:
                sensor_name = sensor_cell
                color_field = stype

            a = tr.find("a")
            url = a["href"] if a and a.has_attr("href") else None
            if url and url.startswith("/"):
                url = BASE + url

            out[key.upper()] = {
                "base_model": key,
                "family": family,
                "mp": parse_mp(cells[i_mp]) if i_mp is not None and i_mp < len(cells) else None,
                "pixel_um": parse_pixel_um(cells[i_pix])
                if i_pix is not None and i_pix < len(cells)
                else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "fps": parse_fps(cells[i_fps]) if i_fps is not None and i_fps < len(cells) else None,
                "sensor": map_sensor(sensor_name),
                "sensor_raw": sensor_name,
                "color_field": color_field,
                "interface": map_interface(cells[i_iface])
                if i_iface is not None and i_iface < len(cells)
                else None,
                "url": url,
                "status_note": status or None,
            }
    return out


def expand_color_models(
    base: str,
    color: str | None,
    color_zh: str | None,
    expand: bool,
    iface: str | None,
) -> list[tuple[str, str | None, str | None]]:
    """Return list of (model, color, color_zh)."""
    if expand:
        # Adimec style: S-65A70JM / S-65A70JC when CXP, else M/C
        if iface and "CXP" in iface.upper():
            return [
                (f"{base}JM/{iface}" if "/" not in base else f"{base}JM", "Mono", "黑白"),
                (f"{base}JC/{iface}" if "/" not in base else f"{base}JC", "Color", "彩色"),
            ]
        return [
            (f"{base}M", "Mono", "黑白"),
            (f"{base}C", "Color", "彩色"),
        ]
    # attach interface hint to model when present in portfolio name style
    model = base
    if iface and iface in {"CXP", "CL", "CXP12", "CXP6"} and not re.search(
        r"/(CL|CXP)", base, re.I
    ):
        model = f"{base}/{iface}"
    return [(model, color, color_zh)]


def fetch_all() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()

    print(f"[portfolio] GET {PORTFOLIO}", flush=True)
    pr = http_get(PORTFOLIO)
    (RAW_DIR / "portfolio.html").write_text(pr.text, encoding="utf-8", errors="ignore")
    portfolio = parse_portfolio(pr.text)
    print(f"[portfolio] mv rows={len(portfolio)}", flush=True)

    series_idx: dict[str, dict[str, Any]] = {}
    for family, url in SERIES_PAGES:
        print(f"[series] {family} {url}", flush=True)
        try:
            r = http_get(url)
        except Exception as e:
            print(f"  fail {e}", flush=True)
            continue
        slug = re.sub(r"[^\w]+", "_", family.lower())
        (RAW_DIR / f"series_{slug}.html").write_text(
            r.text, encoding="utf-8", errors="ignore"
        )
        part = parse_series_tables(r.text, family)
        print(f"  models={len(part)}", flush=True)
        series_idx.update(part)
        time.sleep(0.3)

    # merge: start from series (richer) + portfolio extras
    by_key: dict[str, dict[str, Any]] = {}

    for k, s in series_idx.items():
        by_key[k] = {
            "base_model": s["base_model"],
            "family": s.get("family"),
            "mp": s.get("mp"),
            "pixel_um": s.get("pixel_um"),
            "res_w": s.get("res_w"),
            "res_h": s.get("res_h"),
            "res_text": s.get("res_text"),
            "fps": s.get("fps"),
            "sensor": s.get("sensor"),
            "sensor_raw": s.get("sensor_raw"),
            "color_field": s.get("color_field"),
            "interface": s.get("interface"),
            "url": s.get("url"),
            "source_bits": ["series"],
        }

    for p in portfolio:
        key = p["base_model"].upper()
        if key in by_key:
            b = by_key[key]
            for fld in ("mp", "fps", "sensor", "sensor_raw", "interface", "url"):
                if not b.get(fld) and p.get(fld):
                    b[fld] = p.get(fld)
            b["source_bits"] = list(set(b.get("source_bits", []) + ["portfolio"]))
            if not b.get("family"):
                b["family"] = series_from_model(p["base_model"])
        else:
            by_key[key] = {
                "base_model": p["base_model"],
                "family": series_from_model(p["base_model"]),
                "mp": p.get("mp"),
                "pixel_um": None,
                "res_w": None,
                "res_h": None,
                "res_text": None,
                "fps": p.get("fps"),
                "sensor": p.get("sensor"),
                "sensor_raw": p.get("sensor_raw"),
                "color_field": None,
                "interface": p.get("interface"),
                "url": p.get("url"),
                "source_bits": ["portfolio"],
            }

    rows: list[dict[str, Any]] = []
    for key, b in sorted(by_key.items()):
        color, color_zh, expand = map_color_field(b.get("color_field"))
        # SWIR/UV family overrides
        fam = (b.get("family") or "").lower()
        if "swir" in fam:
            color, color_zh, expand = "SWIR", "SWIR", False
        if fam.endswith("uv") or " uv" in fam:
            color, color_zh, expand = "UV", "UV", False

        iface = b.get("interface")
        variants = expand_color_models(
            b["base_model"], color, color_zh, expand, iface
        )
        for model, c, cz in variants:
            # if expanded JM/JC already encodes interface, ok
            mp = b.get("mp")
            if mp is None and b.get("res_w") and b.get("res_h"):
                mp = round(b["res_w"] * b["res_h"] / 1e6, 2)
            sensor = b.get("sensor")
            rows.append(
                {
                    "model": model,
                    "brand": "ADIMEC",
                    "brand_en": "Teledyne Adimec",
                    "series": series_from_model(model, b.get("family")),
                    "product_family": b.get("family"),
                    "base_model": b["base_model"],
                    "product_name": model,
                    "sensor": sensor,
                    "sensor_raw": b.get("sensor_raw"),
                    "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                    "res_w": b.get("res_w"),
                    "res_h": b.get("res_h"),
                    "res_text": b.get("res_text"),
                    "pixel_um": b.get("pixel_um"),
                    "optical_format": None,
                    "shutter": "Global",  # Adimec MV marketing: global shutter CMOS
                    "color": c,
                    "color_zh": cz,
                    "mp": mp,
                    "fps": b.get("fps"),
                    "interface": iface,
                    "lens_mount": None,
                    "url": b.get("url"),
                    "docs_url": None,
                    "source": "adimec.com/portfolio+series",
                    "status": "online_tables",
                    "scraped_at": scraped_at,
                    "remark": "+".join(b.get("source_bits") or []),
                }
            )

    print(f"[merge] base={len(by_key)} skus={len(rows)}", flush=True)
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
    jpath = CLEAN_DIR / "adimec_cameras.json"
    cpath = CLEAN_DIR / "adimec_cameras.csv"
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
                "brand": "ADIMEC",
                "count": len(rows),
                "source": "adimec.com",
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
            write_chips(build_index(with_s), prefix="adimec_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("brand_en", "品牌英文"),
        ("series", "系列"),
        ("product_family", "产品族"),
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
    ws.title = "ADIMEC面阵"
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
    ws2["A1"] = "Teledyne Adimec — Machine Vision 面阵相机（官网 Portfolio + 系列表）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率宽高: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有产品页: {sum(1 for r in rows if r.get('url'))}"
    ws2["A7"] = "数据来源: adimec.com camera-portfolio + series tables"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v

    out1 = CLEAN_DIR / "adimec_cameras.xlsx"
    out2 = DESKTOP / "ADIMEC_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "ADIMEC_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Adimec MV area-scan from official site").parse_args()
    rows = fetch_all()
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "adimec_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
