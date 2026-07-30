"""
博视像元 BOPIXEL area-scan camera adapter.

Data: layui table JSON on https://www.bopixel.com/product-high-speed.html
Ultra-high-speed (BH-*): product-3d.html?relation_id=722

Usage:
  python -m scrapers.brands.bopixel.adapter
  python -m scrapers.brands.bopixel.adapter --no-ultrahigh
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

BASE = "https://www.bopixel.com"
API_AREA = f"{BASE}/product-high-speed.html"
API_ULTRA = f"{BASE}/product-3d.html"  # series page wires relation_id=722 here
RAW_DIR = _ROOT / "storage" / "raw" / "bopixel"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": f"{BASE}/product-high-speed.html",
    }
)


def http_json(url: str, params: dict[str, Any] | None = None, tries: int = 4) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=50)
            r.raise_for_status()
            # some pages may return HTML if headers wrong
            ct = r.headers.get("content-type", "")
            if "json" not in ct and not r.text.strip().startswith("{"):
                raise RuntimeError(f"not json: {ct} {r.text[:80]!r}")
            return r.json()
        except Exception as e:
            last = e
            time.sleep(0.8 + i)
    raise RuntimeError(f"JSON GET failed {url} {params}: {last}")


def fetch_paginated(url: str, extra: dict[str, Any] | None = None, limit: int = 100) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    total: int | None = None
    while page <= 30:
        params: dict[str, Any] = {"page": page, "limit": limit}
        if extra:
            params.update(extra)
        data = http_json(url, params)
        chunk = data.get("data") or []
        if not isinstance(chunk, list):
            break
        count = data.get("count")
        try:
            total = int(count) if count is not None else total
        except (TypeError, ValueError):
            pass
        print(f"  page={page} n={len(chunk)} count={count}", flush=True)
        if not chunk:
            break
        rows.extend(chunk)
        if total is not None and len(rows) >= total:
            break
        if len(chunk) < limit:
            break
        page += 1
        time.sleep(0.25)
    return rows


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("BH-"):
        return "BH-超高速"
    if m.startswith("BC-SM") or m.startswith("BC-SMS"):
        return "BC-SM"
    if m.startswith("BC-GM") or m.startswith("BC-GMC"):
        return "BC-GM"
    if m.startswith("BC-OM") or m.startswith("BC-OMC"):
        return "BC-OM"
    if m.startswith("BC-"):
        pref = re.match(r"(BC-[A-Z]+)", m)
        return pref.group(1) if pref else "BC"
    if m.startswith("BO-"):
        return "BO"
    pref = re.match(r"([A-Z]{1,4})", m)
    return pref.group(1) if pref else "BOPIXEL"


def map_interface(model: str, remarks: str | None, data_interface: str | None = None) -> str | None:
    blob = f"{model or ''} {remarks or ''} {data_interface or ''}".upper().replace(" ", "")
    if "100G" in blob or "COF100" in blob or "COF" in blob and "100" in blob:
        return "COF-100G"
    if "CXP-12" in blob or "CXP12" in blob:
        return "CXP-12"
    if "CXP-6" in blob or "CXP6" in blob:
        return "CXP-6"
    if "CXP-3" in blob or "CXP3" in blob:
        return "CXP-3"
    if "CXP" in blob or "COAX" in blob:
        return "CXP"
    if "CAMERALINK" in blob or re.search(r"(?<![A-Z])CL(?![A-Z0-9])", blob) or blob.endswith("CL") or "CL," in f"{remarks or ''}".upper():
        if "CLHS" in blob:
            return "CLHS"
        return "CL"
    if "10GIGE" in blob or "10G" in blob:
        return "10GigE"
    if "GIGE" in blob or "千兆" in (data_interface or "") or "千兆以太网" in (data_interface or ""):
        return "GigE"
    if "USB3" in blob or "USB 3" in (remarks or "").upper():
        return "USB3"
    # model suffix heuristics: ...X4 / ...X1 often CXP lanes
    mu = (model or "").upper()
    if re.search(r"12X4|X4N?$", mu) and "CL" not in mu:
        return "CXP"
    if re.search(r"X1N?$", mu) and "CL" not in mu:
        return "CXP"
    if mu.endswith("CL") or "CL" in mu.split("-")[-1]:
        return "CL"
    return None


def map_color(raw: str | None, model: str) -> tuple[str | None, str | None]:
    if raw:
        c = normalize_color(raw)
        if c == "Mono":
            return "Mono", "黑白"
        if c == "Color":
            return "Color", "彩色"
        if c:
            zh = {"SWIR": "SWIR", "UV": "UV", "NIR": "NIR"}.get(c, c)
            return c, zh
    m = (model or "").upper()
    # BC-SMC / BC-GMC / (C) often color
    if re.search(r"(?:^|-)[A-Z]*C\d", m) or "GMC" in m or "OMC" in m or "SMC" in m:
        # careful: BC-SMS is mono; BC-SMC color pattern
        if "SMS" in m:
            return "Mono", "黑白"
        if re.search(r"C\d|GMC|OMC|SMC", m) and "SMS" not in m:
            # e.g. BC-GM10MC12X4
            if re.search(r"MC\d|GMC|OMC|SMC", m):
                return "Color", "彩色"
    if "SWIR" in m:
        return "SWIR", "SWIR"
    if "-M-" in m or m.endswith("-M") or re.search(r"-M-", m):
        return "Mono", "黑白"
    if "-C-" in m or m.endswith("-C"):
        return "Color", "彩色"
    return "Mono", "黑白"


def parse_pixel(um: str | None) -> float | None:
    if not um:
        return None
    # 9.0×9.0 or 4.5um
    m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", um, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return parse_pixel_um(um)


def parse_optical(surface: str | None) -> str | None:
    if not surface:
        return None
    s = surface.strip()
    # 1/1.7 or 对角线长度：39.7mm
    if "对角线" in s or "对角" in s:
        m = re.search(r"(\d+(?:\.\d+)?)\s*mm", s, re.I)
        if m:
            return f"{m.group(1)} mm diag"
    s = s.replace("／", "/")
    if re.match(r"[\d./]+", s):
        if not s.endswith('"') and "/" in s:
            return f'{s}"' if '"' not in s else s
        return s
    return s[:40]


def parse_hxv(hxv: str | None) -> tuple[int | None, int | None, str | None]:
    if not hxv:
        return None, None, None
    s = hxv.replace("×", "x").replace("X", "x").replace("*", "x")
    return parse_resolution_hv(s)


def row_from_area(item: dict[str, Any]) -> dict[str, Any] | None:
    model = (item.get("title") or "").strip()
    if not model:
        return None
    res_w, res_h, res_text = parse_hxv(item.get("hxv"))
    mp = parse_mp(item.get("resolution"))
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    sensor = (item.get("cmos") or "").strip() or None
    if sensor and not re.search(r"[A-Za-z]", sensor):
        sensor = None
    remarks = item.get("remarks")
    color, color_zh = map_color(item.get("colour"), model)
    interface = map_interface(model, remarks)
    pid = item.get("id")
    url = f"{BASE}/product-speed-model/{pid}.html" if pid else API_AREA

    return {
        "model": model,
        "brand": "博视像元",
        "brand_en": "BOPIXEL",
        "series": series_from_model(model),
        "category": "高速面阵",
        "product_name": model,
        "sensor": sensor,
        "sensor_raw": item.get("cmos"),
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": parse_pixel(item.get("um")),
        "optical_format": parse_optical(item.get("surface")),
        "shutter": None,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": parse_fps(item.get("frame")),
        "interface": interface,
        "lens_mount": (item.get("lensInterface") or None),
        "url": url,
        "docs_url": None,
        "source": "bopixel.com/product-high-speed.html JSON",
        "status": "online",
        "scraped_at": date.today().isoformat(),
        "remark": remarks,
        "api_id": pid,
    }


def row_from_ultra(item: dict[str, Any]) -> dict[str, Any] | None:
    model = (item.get("title") or "").strip()
    if not model:
        return None
    res_w, res_h, res_text = parse_hxv(item.get("resolution2"))
    mp = None
    if res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)
    iface = map_interface(model, None, item.get("data_interface"))
    shutter = normalize_shutter(item.get("exposure"))
    color, color_zh = map_color(None, model)
    pid = item.get("id")

    return {
        "model": model,
        "brand": "博视像元",
        "brand_en": "BOPIXEL",
        "series": series_from_model(model),
        "category": "超高速",
        "product_name": model,
        "sensor": None,
        "sensor_raw": None,
        "chip_vendor_guess": None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": parse_pixel(item.get("um")),
        "optical_format": None,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": None,
        "interface": iface,
        "lens_mount": None,
        "url": f"{BASE}/product-pub-succession/722.html",
        "docs_url": None,
        "source": "bopixel.com ultra JSON relation_id=722",
        "status": "online",
        "scraped_at": date.today().isoformat(),
        "remark": f"input={item.get('input_voltage')}; exposure={item.get('exposure')}",
        "api_id": pid,
    }


def fetch_all(*, include_ultra: bool = True) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print("[area] product-high-speed.html", flush=True)
    raw_area = fetch_paginated(API_AREA)
    (RAW_DIR / "api_high_speed.json").write_text(
        json.dumps(raw_area, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = [r for r in (row_from_area(x) for x in raw_area) if r]
    print(f"[area] mapped {len(rows)}", flush=True)

    if include_ultra:
        print("[ultra] product-3d.html?relation_id=722", flush=True)
        try:
            raw_u = fetch_paginated(API_ULTRA, extra={"relation_id": 722})
            (RAW_DIR / "api_ultrahigh.json").write_text(
                json.dumps(raw_u, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            ultra = [r for r in (row_from_ultra(x) for x in raw_u) if r]
            print(f"[ultra] mapped {len(ultra)}", flush=True)
            rows.extend(ultra)
        except Exception as e:
            print(f"[ultra] skip: {e}", flush=True)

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
    # sort by mp desc then model
    out.sort(key=lambda x: (-(x.get("mp") or 0), x.get("model") or ""))
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "bopixel_cameras.json"
    cpath = CLEAN_DIR / "bopixel_cameras.csv"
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
                "brand": "BOPIXEL",
                "count": len(rows),
                "source": "product-high-speed JSON",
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
            write_chips(build_index(with_s), prefix="bopixel_sensors")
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
    ws.title = "博视像元面阵"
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
    ws.column_dimensions["T"].width = 42

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "博视像元 BOPIXEL — 高速面阵（+可选超高速），已排除线阵/3D/读码"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: bopixel.com layui JSON (product-high-speed.html)"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(25), 10):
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

    out1 = CLEAN_DIR / "bopixel_cameras.xlsx"
    out2 = DESKTOP / "博视像元_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "博视像元_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="BOPIXEL 博视像元 area-scan")
    ap.add_argument("--no-ultrahigh", action="store_true", help="skip BH ultra-high-speed series")
    args = ap.parse_args()
    rows = fetch_all(include_ultra=not args.no_ultrahigh)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "bopixel_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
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
