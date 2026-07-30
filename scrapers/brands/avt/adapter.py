"""
Allied Vision (AVT) area-scan camera adapter — official Camera Selector API.

Primary source (default):
  GET https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan/cameradata
  → JSON cameras[] (~690; filter sensorType=area-scan)

Optional fallback only if --allow-offline and API fails:
  Desktop 面阵对比分析表0531.xlsx brand=AVT

Usage:
  python -m scrapers.brands.avt.adapter
  python -m scrapers.brands.avt.adapter --allow-offline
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

BASE = "https://www.alliedvision.com"
CAMERA_DATA_URL = (
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/cameradata"
)
DEFAULT_OFFLINE_XLSX = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "avt"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": (
            f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan"
        ),
    }
)

IFACE_MAP = {
    "gige": "GigE",
    "1000base-t": "GigE",
    "usb 3.0": "USB3",
    "usb3": "USB3",
    "u3": "USB3",
    "10gige": "10GigE",
    "25gige": "25GigE",
    "100gige": "100GigE",
    "5gige": "5GigE",
    "coaxpress": "CXP",
    "camera link": "CL",
    "mipi csi-2": "CSI-2",
    "csi-2": "CSI-2",
    "gmsl2": "GMSL2",
    "fpd-link iii": "FPD-Link III",
    "2gige": "2GigE",
}


def http_get_json(url: str, tries: int = 5, timeout: int = 60) -> Any:
    last: Exception | None = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            print(f"  retry {i + 1}/{tries} {type(e).__name__}: {e}", flush=True)
            time.sleep(1.5 + i)
    raise RuntimeError(f"GET JSON failed {url}: {last}")


def extract_sensor_pn(sensor: str | None) -> str | None:
    if not sensor:
        return None
    s = sensor.strip()
    if not s or s.lower() in {"line-scan-2d", "line-scan-3d", "n/a", "-"}:
        return None
    # "Sony IMX287" / "Gpixel GMAX3265" / "onsemi PYTHON-25K"
    m = re.search(
        r"(IMX[\w-]+|ISX[\w-]+|GMAX[\w-]+|GSENSE[\w-]+|GSPRINT[\w-]+|"
        r"PYTHON[\w-]+|AR0[\w-]+|AR1[\w-]+|AR2[\w-]+|MT9[\w-]+|"
        r"CMV[\w-]+|EV76[\w-]+|ICX[\w-]+|KAI-?[\w-]+|"
        r"LUX\d[\w-]*|"  # LUX13HS — not vendor word "Luxima"
        r"NOIP[\w-]+|CHR[\w-]+)",
        s,
        re.I,
    )
    if m:
        return m.group(1)
    # drop vendor prefix if present
    parts = s.split()
    if len(parts) >= 2 and parts[0].lower() in {
        "sony",
        "onsemi",
        "gpixel",
        "teledyne",
        "ams",
        "cmosis",
        "e2v",
        "luxima",
        "alexima",
    }:
        return parts[-1]
    return s


def map_interface_online(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    key = s.lower()
    if key in IFACE_MAP:
        return IFACE_MAP[key]
    # long IEEE strings → GigE / multi-rate
    if "5gbase" in key or "2.5gbase" in key or "nbase-t" in key:
        return "5GigE"
    if "1000base-t" in key or "gigabit" in key:
        return "GigE"
    if "coax" in key or "cxp" in key:
        return "CXP"
    if "usb 3" in key or "usb3" in key:
        return "USB3"
    if "camera link" in key:
        return "CL"
    if "csi" in key:
        return "CSI-2"
    if "gmsl" in key:
        return "GMSL2"
    if "fpd" in key:
        return "FPD-Link III"
    if "10gig" in key or "10gige" in key:
        return "10GigE"
    if "25gig" in key:
        return "25GigE"
    if "100gig" in key:
        return "100GigE"
    if "5gig" in key:
        return "5GigE"
    return normalize_interface(s) or s


def map_shutter_online(raw: Any) -> str | None:
    if not raw:
        return None
    items = raw if isinstance(raw, list) else [raw]
    labels = [str(x).lower().replace("_", "-") for x in items if x]
    if not labels:
        return None
    has_g = any("global" in x and "reset" not in x for x in labels) or any(
        x == "global-shutter" for x in labels
    )
    has_gr = any("global-reset" in x for x in labels)
    has_r = any("rolling" in x for x in labels)
    if has_g and has_r:
        return "Global & Rolling"
    if has_gr and has_r:
        return "Global Reset & Rolling"
    if has_g:
        return "Global"
    if has_gr:
        return "Global Reset"
    if has_r:
        return "Rolling"
    return normalize_shutter(" ".join(labels))


def map_color_online(chroma: str | None, spectrum: Any) -> tuple[str | None, str | None]:
    specs = []
    if isinstance(spectrum, list):
        specs = [str(x).lower() for x in spectrum]
    elif spectrum:
        specs = [str(spectrum).lower()]

    # spectrum overrides for special bands
    joined = " ".join(specs)
    if "swir" in joined and "visible" not in joined.replace("visible-swir", ""):
        if "extended" in joined or "xswir" in joined:
            return "SWIR", "eSWIR"
        return "SWIR", "SWIR"
    if "uv" in joined and "visible" not in joined:
        return "UV", "UV"

    c = (chroma or "").strip()
    cl = c.lower()
    if cl in {"mono", "monochrome"}:
        if any("nir" in s for s in specs) or "visible-nir" in joined:
            return "NIR", "NIR"
        return "Mono", "黑白"
    if cl in {"color", "colour"}:
        return "Color", "彩色"
    if "mono or color" in cl:
        return "Mono or Color", "彩色/黑白"
    if "polar" in cl:
        return "Polarization", "偏振"
    if c:
        nc = normalize_color(c)
        if nc:
            zh = {
                "Color": "彩色",
                "Mono": "黑白",
                "NIR": "NIR",
                "SWIR": "SWIR",
                "UV": "UV",
                "Polarization": "偏振",
            }.get(nc, c)
            return nc, zh
    return None, None


def map_optical_online(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    s = s.replace("″", '"').replace("”", '"')
    # "11.1mm (Type 2/3)" → prefer Type 2/3"
    m = re.search(r"Type\s*([\d./]+)", s, re.I)
    if m:
        return f'{m.group(1)}"'
    # "28.1mm (Type 1.8)"
    m = re.search(r"\(([^)]+)\)", s)
    if m and re.search(r"\d", m.group(1)):
        inner = m.group(1).replace("Type", "").strip()
        if re.fullmatch(r"[\d./]+", inner):
            return f'{inner}"'
        return inner
    # bare "4/3" / "Type 1.1"
    s2 = re.sub(r"^Type\s*", "", s, flags=re.I).strip()
    if re.fullmatch(r"[\d./]+", s2):
        return f'{s2}"'
    if re.search(r"mm", s, re.I):
        return s
    return fix_optical_format(s) or s


def map_online_camera(cam: dict[str, Any], scraped_at: str) -> dict[str, Any] | None:
    if (cam.get("sensorType") or "").lower() != "area-scan":
        return None

    model = (cam.get("model") or "").strip()
    if not model:
        return None

    res_w = cam.get("resolutionH")
    res_h = cam.get("resolutionV")
    try:
        res_w = int(res_w) if res_w is not None else None
        res_h = int(res_h) if res_h is not None else None
    except (TypeError, ValueError):
        res_w = res_h = None
    if res_w and res_h:
        # sanity: reject line-like tiny height leftovers
        if res_w < 64 or res_h < 64:
            if res_h and res_h < 32:
                return None  # true line-scan slipped through
        mp_est = res_w * res_h / 1e6
        if res_w > 30000 or res_h > 30000 or mp_est > 300:
            res_w = res_h = None

    res_text = f"{res_w}x{res_h}" if res_w and res_h else None
    sensor = extract_sensor_pn(cam.get("sensor"))
    color, color_zh = map_color_online(cam.get("chroma"), cam.get("spectrum"))
    shutter = map_shutter_online(cam.get("shutter"))
    pixel = parse_pixel_um(cam.get("pixelSize"))
    optical = map_optical_online(cam.get("sensorSize"))
    fps = parse_fps(cam.get("framerate"))
    # FP3/GM2 API often returns prose instead of a number
    if fps is None and cam.get("framerate"):
        fr = str(cam.get("framerate"))
        if re.search(r"depend|hardware|register", fr, re.I):
            fps = None  # filled later from CSI-2 sibling
    iface = map_interface_online(cam.get("interface"))
    mp = cam.get("resolutionMP")
    try:
        mp = float(mp) if mp is not None else None
    except (TypeError, ValueError):
        mp = None
    if mp is None and res_w and res_h:
        mp = round(res_w * res_h / 1e6, 2)

    link = cam.get("productSeriesPageLink") or ""
    if link and link.startswith("/"):
        url = BASE + link
    elif link:
        url = link
    else:
        url = None

    family = (cam.get("productFamilyName") or "").strip() or None
    series = (cam.get("productSeriesName") or "").strip() or family

    return {
        "model": model,
        "brand": "AVT",
        "series": series,
        "product_family": family,
        "product_name": model,
        "sensor": sensor,
        "sensor_raw": (cam.get("sensor") or None),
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
        "lens_mount": None,
        "url": url,
        "docs_url": None,
        "product_id": cam.get("id"),
        "source": "alliedvision.com/cameradata",
        "status": "online_selector",
        "scraped_at": scraped_at,
        "remark": None,
    }


def alvium_model_suffix(model: str | None) -> str | None:
    """Extract Alvium model token e.g. '040', '030 VSWIR', '507 POL' from GM2/FP3/1800 names."""
    m = re.search(
        r"(?:GM2|FP3|1800\s*[CUG5]*|1500\s*C|G1|G5)[-\s]+(.+)$",
        model or "",
        re.I,
    )
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(1).strip().upper())


def fill_fps_from_alvium_siblings(rows: list[dict[str, Any]]) -> int:
    """Fill FP3/GM2 missing fps from same-suffix Alvium CSI-2 / USB peers.

    AVT documents FP3/GM2 as 'Mainly depends on hardware…' in the selector API.
    Official docs state they share sensors/features with Alvium 1800 C CSI-2; we use
    the CSI-2 sibling max fps as reference (prefer MIPI CSI-2, then USB3, then 5GigE).
    """
    # suffix → list of (fps, interface, model)
    by_suf: dict[str, list[tuple[float, str, str]]] = {}
    for r in rows:
        fps = r.get("fps")
        try:
            fps_f = float(fps) if fps not in (None, "") else None
        except (TypeError, ValueError):
            fps_f = None
        if fps_f is None or fps_f <= 0:
            continue
        series = (r.get("series") or "").upper()
        model = r.get("model") or ""
        # only use non-FP3/GM2 as donors
        if re.search(r"\b(FP3|GM2)\b", series) or re.search(
            r"Alvium\s+(FP3|GM2)", model, re.I
        ):
            continue
        suf = alvium_model_suffix(model)
        if not suf:
            continue
        iface = (r.get("interface") or "").upper()
        by_suf.setdefault(suf, []).append((fps_f, iface, model))

    def pick_fps(suf: str) -> tuple[float | None, str | None]:
        cands = by_suf.get(suf) or []
        if not cands:
            return None, None
        # priority: CSI-2 > USB3 > 5GigE > others (max among preferred class)
        def score(iface: str) -> int:
            if "CSI" in iface or "MIPI" in iface:
                return 0
            if "USB3" in iface or "USB 3" in iface:
                return 1
            if "5GIG" in iface:
                return 2
            if "GIGE" in iface:
                return 3
            return 4

        cands = sorted(cands, key=lambda x: (score(x[1]), -x[0]))
        return cands[0][0], cands[0][2]

    filled = 0
    for r in rows:
        # only when real fps missing — write fps_est (UI must not show as fps)
        try:
            has_real = r.get("fps") not in (None, "", 0) and float(r.get("fps")) > 0
        except (TypeError, ValueError):
            has_real = False
        if has_real:
            continue
        series = (r.get("series") or "")
        model = r.get("model") or ""
        if not (
            re.search(r"FP3|GM2", series, re.I)
            or re.search(r"Alvium\s+(FP3|GM2)", model, re.I)
        ):
            continue
        suf = alvium_model_suffix(model)
        if not suf:
            continue
        fps, donor = pick_fps(suf)
        if fps is None:
            continue
        r["fps_est"] = fps
        r["fps_est_method"] = "alvium_csi2_sibling"
        r["fps_est_source"] = (
            f"~{fps} from {donor} (same Alvium suffix; FP3/GM2 API has no numeric rate)"
        )
        r["data_flag_fps"] = "estimated_sibling_not_measured"
        r["data_source_fps"] = "alvium_csi2_sibling"
        # keep fps empty — not real acquisition; UI shows —
        r["fps"] = None
        note = f"fps_est_sibling: ~{fps} from {donor} (NOT measured; UI hidden)"
        prev = r.get("remark") or ""
        if "fps_est_sibling" not in prev:
            r["remark"] = f"{prev} | {note}".strip(" |")
        filled += 1
    return filled


def fetch_online() -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[api] GET {CAMERA_DATA_URL}", flush=True)
    data = http_get_json(CAMERA_DATA_URL)
    raw_path = RAW_DIR / "cameradata.json"
    raw_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[api] saved {raw_path}", flush=True)

    cams = data.get("cameras") or []
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    skipped_non_area = 0
    for cam in cams:
        if (cam.get("sensorType") or "").lower() != "area-scan":
            skipped_non_area += 1
            continue
        row = map_online_camera(cam, scraped_at)
        if row:
            rows.append(row)
    nfill = fill_fps_from_alvium_siblings(rows)
    print(
        f"[api] total={len(cams)} area_rows={len(rows)} skipped_non_area={skipped_non_area} "
        f"fps_sibling_fill={nfill}",
        flush=True,
    )
    return rows


def fill_fps_on_clean(*, write: bool = True) -> list[dict[str, Any]]:
    """Re-fill FP3/GM2 fps from Alvium siblings on existing clean JSON."""
    jpath = CLEAN_DIR / "avt_cameras.json"
    rows = json.loads(jpath.read_text(encoding="utf-8"))
    before = sum(1 for r in rows if r.get("fps") not in (None, "", 0))
    n = fill_fps_from_alvium_siblings(rows)
    after = sum(1 for r in rows if r.get("fps") not in (None, "", 0))
    print(f"[fps-fill] sibling={n}  with_fps {before} → {after} / {len(rows)}", flush=True)
    if write:
        write_outputs(rows)
    return rows


# ---------- offline fallback (opt-in only) ----------

IFACE_OFFLINE = {
    "u3": "USB3",
    "u2": "USB2",
    "gige": "GigE",
    "2gige": "2GigE",
    "cxp6": "CXP6",
    "1394b": "FireWire800",
    "1394a": "FireWire400",
    "csi-2": "CSI-2",
}


def _is_yes(val: Any) -> bool:
    if val is None:
        return False
    return str(val).strip() in {"是", "Y", "y", "Yes", "YES", "true", "True", "1"}


def load_offline(xlsx: Path) -> list[dict[str, Any]]:
    if not xlsx.is_file():
        raise FileNotFoundError(f"offline workbook not found: {xlsx}")
    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["总表"]
    it = ws.iter_rows(values_only=True)
    headers = [str(c).strip() if c is not None else "" for c in next(it)]
    idx = {h: i for i, h in enumerate(headers) if h}

    def cell(row: tuple, *names: str) -> Any:
        for n in names:
            if n in idx:
                return row[idx[n]]
        return None

    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    skip_p = skip_d = 0
    for raw in it:
        brand = cell(raw, "品牌")
        if not brand or str(brand).strip().upper() != "AVT":
            continue
        if _is_yes(cell(raw, "是否促销")):
            skip_p += 1
            continue
        if _is_yes(cell(raw, "是否停产")):
            skip_d += 1
            continue
        model = str(cell(raw, "型号") or "").strip()
        if not model:
            continue
        res_raw = cell(raw, "分辨率")
        res_w = res_h = res_text = None
        if res_raw is not None:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        sensor = str(cell(raw, "传感器") or "").strip() or None
        color_raw = cell(raw, "颜色")
        color = normalize_color(str(color_raw)) if color_raw else None
        color_zh = str(color_raw).strip() if color_raw else None
        shutter = normalize_shutter(str(cell(raw, "曝光模式") or "").strip() or None)
        iface_raw = str(cell(raw, "接口") or "").strip()
        iface = IFACE_OFFLINE.get(iface_raw.lower(), normalize_interface(iface_raw) or iface_raw)
        optic = fix_optical_format(cell(raw, "光学接口"))
        if optic and not optic.endswith('"') and re.fullmatch(r"[\d./]+", optic):
            optic = f'{optic}"'
        rows.append(
            {
                "model": model,
                "brand": "AVT",
                "series": model.split()[0] if model else "AVT",
                "product_family": None,
                "product_name": model,
                "sensor": sensor,
                "sensor_raw": sensor,
                "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell(raw, "像元大小")),
                "optical_format": optic,
                "shutter": shutter,
                "color": color,
                "color_zh": color_zh,
                "mp": parse_mp(cell(raw, "像素数")),
                "fps": parse_fps(cell(raw, "帧率")),
                "interface": iface,
                "lens_mount": None,
                "url": None,
                "docs_url": None,
                "product_id": None,
                "source": "面阵对比分析表0531.xlsx#总表",
                "status": "offline_0531_fallback",
                "scraped_at": scraped_at,
                "remark": "API 失败时的离线兜底",
            }
        )
    wb.close()
    print(f"[offline] rows={len(rows)} skip_promo={skip_p} skip_disc={skip_d}", flush=True)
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

    jpath = CLEAN_DIR / "avt_cameras.json"
    cpath = CLEAN_DIR / "avt_cameras.csv"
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
                "brand": "AVT",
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

        write_chips(
            build_index([r for r in rows if r.get("sensor")]),
            prefix="avt_sensors",
        )
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("product_family", "产品族"),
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
    ws.title = "AVT面阵"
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
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["U"].width = 40

    src = rows[0].get("source") if rows else ""
    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "Allied Vision (AVT) — 面阵工业相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A7"] = f"有产品页URL: {sum(1 for r in rows if r.get('url'))}"
    ws2["A8"] = f"数据来源: {src}"
    ws2["A9"] = "说明: 含 Allied Vision + SVS-Vistek 并入后的面阵选型器全量"
    ws2["A11"] = "产品族分布"
    for i, (k, v) in enumerate(
        Counter(r.get("product_family") for r in rows).most_common(25), 12
    ):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "曝光分布"
    for i, (k, v) in enumerate(Counter(r.get("shutter") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "avt_cameras.xlsx"
    out2 = DESKTOP / "AVT_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "AVT_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="AVT area-scan cameras from official API")
    ap.add_argument(
        "--allow-offline",
        action="store_true",
        help="If online API fails, fall back to 0531 xlsx (off by default)",
    )
    ap.add_argument("--offline-only", action="store_true", help="Force offline xlsx only")
    ap.add_argument(
        "--fill-fps-only",
        action="store_true",
        help="Only fill FP3/GM2 fps from Alvium CSI-2 siblings (no network)",
    )
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_OFFLINE_XLSX)
    args = ap.parse_args()

    if args.fill_fps_only:
        fill_fps_on_clean(write=True)
    else:
        rows: list[dict[str, Any]] = []
        if args.offline_only:
            print("[mode] offline-only", flush=True)
            rows = load_offline(args.xlsx)
            fill_fps_from_alvium_siblings(rows)
        else:
            try:
                rows = fetch_online()
            except Exception as e:
                print(f"[api] FAILED: {e}", flush=True)
                if args.allow_offline:
                    print("[mode] falling back to offline xlsx", flush=True)
                    rows = load_offline(args.xlsx)
                    fill_fps_from_alvium_siblings(rows)
                else:
                    raise SystemExit(
                        "Online API failed. Re-run with --allow-offline to use 0531 xlsx, "
                        "or fix network access to alliedvision.com."
                    ) from e

        if not rows:
            raise SystemExit("no rows collected")

        write_outputs(rows)

    clean = json.loads((CLEAN_DIR / "avt_cameras.json").read_text(encoding="utf-8"))
    print("[summary] family", Counter(r.get("product_family") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common(12))
    print("[summary] shutter", Counter(r.get("shutter") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"fps={sum(1 for r in clean if r.get('fps') not in (None, '', 0))} "
        f"shutter={sum(1 for r in clean if r.get('shutter'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"url={sum(1 for r in clean if r.get('url'))} "
        f"source={clean[0].get('source') if clean else None}",
        flush=True,
    )


if __name__ == "__main__":
    main()
