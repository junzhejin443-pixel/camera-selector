"""
Imperx area-scan camera adapter — official Camera Selector API + CCD table.

Primary:
  GET https://phplaravel-1490141-5681968.cloudwaysapps.com/api/camera2s

Secondary (CCD Bobcat etc.):
  https://www.imperx.com/ccd-cameras/ HTML tables

Usage:
  python -m scrapers.brands.imperx.adapter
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

API_URL = "https://phplaravel-1490141-5681968.cloudwaysapps.com/api/camera2s"
CCD_URL = "https://www.imperx.com/ccd-cameras/"
CMOS_URL = "https://www.imperx.com/cmos-cameras/"  # fallback if API fails
RAW_DIR = _ROOT / "storage" / "raw" / "imperx"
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
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://imperx.com/camera-selector/",
    }
)


def http_get(url: str, tries: int = 5, timeout: int = 60) -> requests.Response:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            time.sleep(1.2 + i)
    raise RuntimeError(f"GET failed {url}: {last}")


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    # CLF-C1621M / POE-C1911C / CXP-C1640 / P67-C1911 / SDI-C1911 / SFP-C1640
    m2 = re.match(r"([A-Z0-9]+)-([A-Z])\d+", m)
    if m2:
        pref, letter = m2.group(1), m2.group(2)
        if letter == "C":
            return f"Cheetah/{pref}"
        if letter == "T":
            return f"Tiger/{pref}"
        if letter == "B":
            return f"Bobcat/{pref}"
        if letter == "P":
            return f"SWIR/{pref}"
    # bare B1040 Bobcat
    if re.match(r"B\d{4}", m):
        return "Bobcat"
    if re.match(r"T\d{4}", m):
        return "Tiger"
    if re.match(r"C\d{4}", m):
        return "Cheetah"
    pref = re.match(r"([A-Z0-9]+)", m)
    return pref.group(1) if pref else "Imperx"


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    low = s.lower().replace(" ", "")
    if "10" in low and ("gige" in low or "gig" in low) and "fiber" in low:
        return "10GigE-Fiber"
    if "10" in low and ("gige" in low or "fiber" in low or "sfp" in low):
        return "10GigE"
    if "coax" in low or "cxp" in low:
        return "CXP"
    if "camera link" in low or "cameralink" in low or re.search(r"\bcl\b", low):
        if "full" in low:
            return "CL-Full"
        if "medium" in low:
            return "CL-Medium"
        if "base" in low:
            return "CL-Base"
        return "CL"
    if "hd-sdi" in low or "sdi" in low:
        return "HD-SDI"
    if "gige" in low or "gigabit" in low or "poe" in low:
        return "GigE"
    if "usb3" in low or "u3v" in low:
        return "USB3"
    # multi
    if "," in s or "/" in s:
        parts = re.split(r"[,/]", s)
        mapped = []
        for p in parts:
            m = map_interface(p.strip())
            if m and m not in mapped:
                mapped.append(m)
        if mapped:
            return "/".join(mapped)
    return s[:50]


def map_color(spectrum: str | None, model: str) -> tuple[str | None, str | None]:
    if spectrum:
        s = spectrum.upper().replace(" ", "")
        if "SWIR" in s:
            return "SWIR", "SWIR"
        if "UV" in s or "ULTRAVIOLET" in s:
            return "UV", "UV"
        if "POLAR" in s:
            return "Polarization", "偏振"
        if "MONO" in s and "COLOR" in s:
            # model already split usually
            pass
        if s in {"MONO", "MONOCHROME"} or (s.startswith("MONO") and "COLOR" not in s):
            return "Mono", "黑白"
        if s in {"COLOR", "COLOUR"} or (s.startswith("COLOR") and "MONO" not in s):
            return "Color", "彩色"
        if "CFA" in s and "MONO" in s:
            return "Mono or Color", "彩色/黑白"
    mu = (model or "").upper()
    if mu.endswith("M") or re.search(r"M$", mu):
        return "Mono", "黑白"
    if mu.endswith("C") or re.search(r"C$", mu):
        return "Color", "彩色"
    if "MONO" in mu:
        return "Mono", "黑白"
    if "COLOR" in mu:
        return "Color", "彩色"
    return None, None


def map_sensor(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip()
    s = re.sub(r"^(Sony\s+Pregius\s*S?\s*|Sony\s+SenSWIR™?\s*|Sony\s+)", "", s, flags=re.I)
    s = s.replace("IMX-", "IMX").replace("™", "")
    m = re.search(
        r"(IMX[\w-]+|KAI-?[\w-]+|KAC-?[\w-]+|PYTHON[\w-]+|GMAX[\w-]+|"
        r"CMV[\w-]+|AR0[\w-]+)",
        s,
        re.I,
    )
    if m:
        return m.group(1).replace("KAI", "KAI-") if m.group(1).upper().startswith("KAI") and "-" not in m.group(1) else m.group(1)
    # fix KAI-01050 style already
    if re.match(r"KAI", s, re.I):
        return s.split()[0]
    return s[:40]


def map_optical(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip().replace("″", '"').replace("”", '"')
    if not s.endswith('"') and re.fullmatch(r"[\d./]+", s.replace('"', "")):
        return f'{s}"'
    return s


def map_api_camera(cam: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    if cam.get("isVisible") is not None and int(cam.get("isVisible") or 0) != 1:
        return None
    model = (cam.get("model") or "").strip()
    if not model:
        return None

    res_raw = cam.get("resolution") or ""
    res_w, res_h, res_text = parse_resolution_hv(
        str(res_raw).replace("×", "x").replace("X", "x").replace("*", "x")
    )
    if res_w and res_h and res_h <= 4 and res_w >= 512:
        return None  # line residual

    sensor = map_sensor(cam.get("sensor_name"))
    color, color_zh = map_color(cam.get("spectrum"), model)
    # SWIR flag
    if cam.get("swir") or (cam.get("spectrum") or "").upper().find("SWIR") >= 0:
        if "IMX99" in (sensor or "").upper() or cam.get("swir"):
            color, color_zh = "SWIR", "SWIR"

    features = []
    if cam.get("tec"):
        features.append("TEC")
    if cam.get("ip67"):
        features.append("IP67")
    if cam.get("swir"):
        features.append("SWIR")
    if cam.get("smart"):
        features.append("Smart")

    mp = parse_mp(cam.get("megapixel"))
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    return {
        "model": model,
        "brand": "Imperx",
        "series": series_from_model(model),
        "product_name": model,
        "sensor_type": cam.get("type"),  # CMOS/CCD
        "sensor": sensor,
        "sensor_raw": cam.get("sensor_name"),
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": None,
        "optical_format": map_optical(cam.get("optical_size")),
        "shutter": "Global" if (cam.get("type") or "").upper() == "CMOS" else None,
        "color": color,
        "color_zh": color_zh,
        "mp": mp,
        "fps": parse_fps(cam.get("fps")),
        "interface": map_interface(cam.get("interfaces")),
        "lens_mount": None,
        "features": ", ".join(features) if features else None,
        "url": cam.get("hyperlink"),
        "docs_url": None,
        "product_id": cam.get("id"),
        "source": "imperx camera2s API",
        "status": "online_api",
        "scraped_at": scraped_at,
        "remark": None,
    }


def fetch_api() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    print(f"[api] GET {API_URL}", flush=True)
    r = http_get(API_URL)
    (RAW_DIR / "camera2s.json").write_bytes(r.content)
    payload = r.json()
    cams = payload.get("data") or []
    print(f"[api] total={payload.get('meta', {}).get('total')} got={len(cams)}", flush=True)
    rows = []
    for cam in cams:
        row = map_api_camera(cam, scraped_at)
        if row:
            rows.append(row)
    return rows


def fetch_ccd_html() -> list[dict[str, Any]]:
    """Bobcat CCD rows from official table (not always in API)."""
    scraped_at = date.today().isoformat()
    print(f"[ccd] GET {CCD_URL}", flush=True)
    r = http_get(CCD_URL)
    (RAW_DIR / "ccd_cameras.html").write_text(r.text, encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(r.text, "html.parser")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if len(trs) < 2:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]
        if not any("model" in h for h in hdr):
            continue
        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not cells or cells[0].lower() == "model":
                continue
            model = cells[0].strip()
            if model in seen:
                continue
            # CCD table: Model, Type, MP, Res, Sensor, Optical, FPS, Spectrum, Interfaces
            if len(cells) < 7:
                continue
            typ = cells[1] if len(cells) > 1 else "CCD"
            if typ and typ.upper() not in {"CCD", "CMOS", ""}:
                # might still be valid
                pass
            res_w, res_h, res_text = parse_resolution_hv(
                cells[3].replace("×", "x").replace("X", "x") if len(cells) > 3 else ""
            )
            sensor = map_sensor(cells[4] if len(cells) > 4 else None)
            color, color_zh = map_color(cells[7] if len(cells) > 7 else None, model)
            # expand mono|color into two if not already M/C model
            spectrum = cells[7] if len(cells) > 7 else ""
            variants = [(model, color, color_zh)]
            if "MONO" in spectrum.upper() and "COLOR" in spectrum.upper() and not re.search(
                r"[MC]$", model
            ):
                variants = [(f"{model}M", "Mono", "黑白"), (f"{model}C", "Color", "彩色")]

            for m, c, cz in variants:
                if m in seen:
                    continue
                seen.add(m)
                rows.append(
                    {
                        "model": m,
                        "brand": "Imperx",
                        "series": series_from_model(m),
                        "product_name": m,
                        "sensor_type": typ or "CCD",
                        "sensor": sensor,
                        "sensor_raw": cells[4] if len(cells) > 4 else None,
                        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                        "res_w": res_w,
                        "res_h": res_h,
                        "res_text": res_text,
                        "pixel_um": None,
                        "optical_format": map_optical(cells[5] if len(cells) > 5 else None),
                        "shutter": None,
                        "color": c,
                        "color_zh": cz,
                        "mp": parse_mp(cells[2]) if len(cells) > 2 else None,
                        "fps": parse_fps(cells[6]) if len(cells) > 6 else None,
                        "interface": map_interface(cells[8] if len(cells) > 8 else cells[-1]),
                        "lens_mount": None,
                        "features": None,
                        "url": CCD_URL,
                        "docs_url": None,
                        "product_id": None,
                        "source": "imperx.com/ccd-cameras",
                        "status": "online_ccd_table",
                        "scraped_at": scraped_at,
                        "remark": "Bobcat CCD from catalog table",
                    }
                )
    print(f"[ccd] rows={len(rows)}", flush=True)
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
    jpath = CLEAN_DIR / "imperx_cameras.json"
    cpath = CLEAN_DIR / "imperx_cameras.csv"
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
                "brand": "Imperx",
                "count": len(rows),
                "source": "camera2s API + ccd table",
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
            write_chips(build_index(with_s), prefix="imperx_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("product_name", "产品名称"),
        ("sensor_type", "传感器类型CMOS/CCD"),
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
        ("features", "特性"),
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "Imperx面阵"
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
    ws.column_dimensions["A"].width = 18

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Imperx — 工业面阵相机（官网 Camera Selector API + CCD 表）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有产品页: {sum(1 for r in rows if r.get('url'))}"
    ws2["A7"] = "数据来源: phplaravel.../api/camera2s + ccd-cameras/"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 10):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D9"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 10):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G9"] = "传感器类型"
    for i, (k, v) in enumerate(Counter(r.get("sensor_type") for r in rows).most_common(), 10):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "imperx_cameras.xlsx"
    out2 = DESKTOP / "Imperx_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "Imperx_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    argparse.ArgumentParser(description="Imperx cameras from official API").parse_args()
    rows = fetch_api()
    # merge CCD not in API
    try:
        ccd = fetch_ccd_html()
        api_models = {(r.get("model") or "").upper() for r in rows}
        for r in ccd:
            if (r.get("model") or "").upper() not in api_models:
                rows.append(r)
    except Exception as e:
        print(f"[ccd] skip: {e}", flush=True)

    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "imperx_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common(12))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] type", Counter(r.get("sensor_type") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"url={sum(1 for r in clean if r.get('url'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
