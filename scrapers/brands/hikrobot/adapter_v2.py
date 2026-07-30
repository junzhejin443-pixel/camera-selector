"""
Hikrobot (海康机器人) area-scan camera scraper V2.

Uses overseas catalog PDF and global website to get actual chip models
(IMX297, IMX264, XGS5000, GMAX3405, PYTHON480, etc.).

Does NOT overwrite existing clean data — outputs to separate files.

Usage:
  python -m scrapers.brands.hikrobot.adapter_v2
  python -m scrapers.brands.hikrobot.adapter_v2 --from-pdf-only
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.normalize_sensors import _guess_vendor

BASE_EN = "https://www.hikrobotics.com"
BASE_CN = "https://www.hikrobotics.com"
LIST_URL = f"{BASE_CN}/cn/Api/Foreground/Vision/VisionProductContent"
DETAIL_URL = f"{BASE_CN}/cn/Api/Foreground/Vision/VisionProductConfig"
TYPE_URL = f"{BASE_CN}/cn/Api/Foreground/Vision/VisionProductType"

# Series mapping
AREA_SERIES = {
    259: "工业面阵全系列",
    355: "CT",
    249: "CS",
    283: "CU",
    44: "CH",
    96: "CB",
    42: "CE",
    43: "CA",
}

RAW_DIR = _ROOT / "storage" / "raw" / "hikrobot_v2"
CLEAN_DIR = _ROOT / "storage" / "clean"
CLEAN_DIR.mkdir(exist_ok=True)

_SESSION = None


def _make_session():
    import requests
    class GBSession(requests.Session):
        def get(self, url, **kwargs):
            r = super().get(url, **kwargs)
            r._content_consumed = True
            return r

        def post(self, url, **kwargs):
            r = super().post(url, **kwargs)
            r._content_consumed = True
            return r

    s = GBSession()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": BASE_CN,
        "Referer": f"{BASE_CN}/cn/machinevision/visionproduct/?typeId=27&id=259",
    })
    return s

_session = _make_session()


def fetch_list(secondary_id: str = "259", page: int = 1, size: int = 50):
    body = {
        "firstModuleId": "27",
        "page": page,
        "secondaryModuleId": secondary_id,
        "size": size,
        "screening": [],
        "showEol": False,
    }
    resp = _session.post(LIST_URL, json=body, timeout=30)
    resp.raise_for_status()
    # API returns GBK encoding
    resp.encoding = 'gbk'
    return resp.json()


def fetch_detail(product_id: str):
    resp = _session.get(f"{DETAIL_URL}?id={product_id}", timeout=30)
    resp.raise_for_status()
    resp.encoding = 'gbk'
    return resp.json()


# ---------------------------------------------------------------------------
# Parse overseas PDF catalog to get sensor model per model name
# ---------------------------------------------------------------------------
def parse_pdf_catalog() -> dict[str, str]:
    """Download and parse overseas PDF catalog to extract sensor model per camera model.

    Returns dict: {model_name_lower -> sensor_model}
    """
    import requests
    from io import BytesIO

    # Try main overseas catalog PDF
    pdf_urls = [
        "https://ik.imagekit.io/4gajff5ct/wp-content/uploads/2026/01/Machine-Vision-Standard-Product-Catalog_2025Q4.pdf",
        "https://cle.e-clectic.ch/wp-content/uploads/2024/12/Hikrobot-Machine-Vision-Product-Catalog_V.101.EN_.22Q2.1.pdf",
        "https://www.maxxvision.com/downloads/Kataloge/Hikrobot/Hikrobot_Catalog_MV.pdf",
    ]

    model_sensor = {}

    for pdf_url in pdf_urls:
        try:
            print(f"  Trying PDF: {pdf_url[-60:]}")
            resp = _session.get(pdf_url, timeout=60, stream=True)
            if resp.status_code != 200:
                continue

            # Try to parse PDF
            try:
                from pdfminer.high_level import extract_text
            except ImportError:
                try:
                    import pdfplumber
                    pdfplumber = None  # will use alternative
                except ImportError:
                    print("  pdfminer not installed, skipping PDF")
                    continue

            pdf_bytes = BytesIO(resp.content)
            try:
                text = extract_text(pdf_bytes)
            except Exception as e:
                print(f"  PDF parse error: {e}")
                continue

            # Extract table rows like:
            # MV-CS004-10GM  IMX297  ... or
            # | MV-CS004-10GM | IMX297 | 1/2.9" | Global | ...
            lines = text.split('\n')
            for line in lines:
                # Match patterns like "MV-CS004-10GM" followed by sensor model
                # Sensor model is IMX/AR/GS/XGS/PYTHON/GMAX/ATTO/etc. prefix
                m = re.search(
                    r'(?:\|?\s*)(MV-[A-Z]{1,3}[A-Z0-9]{2,}[\w-]+?)\s+(?:IMX|AR\d{3}|PYTHON|XGS|GMAX|GSENSE|ATTO|PICO|YOCTO|STACKED|BSI|PYTH)\w*',
                    line,
                    re.IGNORECASE
                )
                if not m:
                    # Try: model then sensor in same cell
                    m = re.search(r'(MV-[A-Z]{1,3}[A-Z0-9-]+)\s+([A-Z]{2,}\d{3,}[\w]*)', line)
                if m:
                    model = m.group(1).strip().strip('|').strip()
                    sensor = m.group(2).strip().strip('|').strip()
                    if model.startswith('MV-') and len(sensor) > 2:
                        model_sensor[model.upper()] = sensor
                        print(f"    Found: {model} -> {sensor}")

            if model_sensor:
                print(f"  Got {len(model_sensor)} entries from PDF")
                break
        except Exception as e:
            print(f"  PDF error: {e}")
            continue

    return model_sensor


# ---------------------------------------------------------------------------
# Main parse from API (with correct encoding)
# ---------------------------------------------------------------------------
def parse_area_v2(series_id: int = 259, size: int = 50, max_pages: int = 20) -> list[dict]:
    """Parse area-scan cameras from API with correct encoding."""
    cameras = []
    page = 1
    while page <= max_pages:
        print(f"  Page {page}...", end=" ")
        try:
            data = fetch_list(str(series_id), page, size)
        except Exception as e:
            print(f"Error: {e}")
            break

        content = data.get("data", {}).get("VisionProductContent", {})
        records = content.get("records", []) if isinstance(content, dict) else (content or [])
        if not records:
            break

        for rec in records:
            cam = {}
            cam["model"] = rec.get("productName", "")
            # Fix encoding - some fields are GBK encoded
            name = rec.get("productName", "") or ""
            # Try GBK decode if it looks garbled
            try:
                name_bytes = name.encode('latin1')
                cam["model"] = name_bytes.decode('gbk')
            except Exception:
                pass

            cam["brand"] = "Hikrobot"
            cam["series"] = AREA_SERIES.get(series_id, "")

            # Parse config columns
            cols = rec.get("VisionConfigDisplay", [])
            # cols: [传感器型号, 分辨率, 最大帧率, 数据接口, 黑白/彩色]
            sensor_col = cols[0] if len(cols) > 0 else ""
            res_col = cols[1] if len(cols) > 1 else ""
            fps_col = cols[2] if len(cols) > 2 else ""
            iface_col = cols[3] if len(cols) > 3 else ""
            color_col = cols[4] if len(cols) > 4 else ""

            # Fix encoding on sensor column
            try:
                sensor_bytes = sensor_col.encode('latin1')
                sensor_col = sensor_bytes.decode('gbk')
            except Exception:
                pass

            # Try to extract IMX/AR/XGS/etc from sensor column
            sensor_match = re.search(
                r'(IMX\d+|AR\d+|PYTHON\d+|XGS\d+|GMAX\d+|GSENSE\d+|ATTO\d+|PICO\d+|YOCTO\d+)',
                sensor_col,
                re.IGNORECASE
            )
            if sensor_match:
                cam["sensor"] = sensor_match.group(0).upper()
            else:
                # Keep as-is (might be "背照式BSI" etc)
                cam["sensor"] = sensor_col

            # Parse resolution
            res = parse_resolution_hv(res_col)
            if res:
                cam["resolution"] = f"{res[0]}x{res[1]}"
                cam["res_w"] = res[0]
                cam["res_h"] = res[1]

            # Parse fps
            fps = parse_fps(fps_col)
            if fps:
                cam["max_fps"] = fps

            # Parse interface
            iface = normalize_interface(iface_col)
            if iface:
                cam["interface"] = iface

            # Parse color
            color_val = color_col.lower() if color_col else ""
            if "彩" in color_val or "color" in color_val or "c" in color_val:
                cam["color"] = "Color"
            elif "黑" in color_val or "mono" in color_val or "m" in color_val:
                cam["color"] = "Mono"

            # Get detail for additional fields
            product_id = str(rec.get("id", ""))
            if product_id:
                try:
                    detail = fetch_detail(product_id)
                    _parse_detail(detail, cam)
                except Exception:
                    pass

            if cam.get("model"):
                cameras.append(cam)

        print(f"got {len(records)} records (total: {len(cameras)})")
        page += 1
        time.sleep(0.3)

    return cameras


def _parse_detail(detail: dict, cam: dict):
    """Parse detail API response into camera dict."""
    configs = detail.get("data", {}).get("VisionProductConfig", [])
    for cfg in configs:
        key = cfg.get("configName", "")
        val = cfg.get("configValue", "")

        # Fix encoding
        try:
            val_bytes = val.encode('latin1')
            val = val_bytes.decode('gbk')
        except Exception:
            pass

        key_lower = key.lower()

        # Pixel size
        if "像元" in key_lower or "pixel" in key_lower:
            px = parse_pixel_um(val)
            if px and not cam.get("pixel_um"):
                cam["pixel_um"] = px

        # Optical format
        if "光学" in key_lower or "sensor size" in key_lower:
            if val and not cam.get("optical_format"):
                cam["optical_format"] = val

        # Shutter
        if "快门" in key_lower or "shutter" in key_lower:
            shutter = normalize_shutter(val)
            if shutter and not cam.get("shutter"):
                cam["shutter"] = shutter

        # Sensor (from detail, sometimes more specific)
        if ("传感器" in key_lower or "sensor" in key_lower) and not cam.get("sensor"):
            m = re.search(
                r'(IMX\d+|AR\d+|PYTHON\d+|XGS\d+|GMAX\d+|GSENSE\d+|ATTO\d+|PICO\d+|STACKED\s*BSI)',
                val,
                re.IGNORECASE
            )
            if m:
                cam["sensor"] = m.group(0).upper()

    # Infer vendor from sensor
    sensor = cam.get("sensor", "")
    if sensor:
        vendor = _guess_vendor(sensor)
        if vendor:
            cam["chip_vendor_guess"] = vendor


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Hikrobot V2 scraper (overseas PDF + API)")
    ap.add_argument("--max-pages", type=int, default=20)
    ap.add_argument("--size", type=int, default=50)
    ap.add_argument("--from-pdf-only", action="store_true")
    args = ap.parse_args()

    print("=== Hikrobot V2 Area-Scan Scraper ===")

    # Try to get sensor model from PDF catalog first
    pdf_map = {}
    if not args.from_pdf_only:
        print("\n[1] Fetching overseas PDF catalog for chip models...")
        try:
            pdf_map = parse_pdf_catalog()
        except Exception as e:
            print(f"PDF fetch failed: {e}")

    # Parse from API
    print("\n[2] Fetching from API...")
    cameras = parse_area_v2(259, args.size, args.max_pages)

    # Apply PDF sensor map where available
    fixed_count = 0
    for c in cameras:
        model_upper = c.get("model", "").upper()
        if model_upper in pdf_map:
            sensor_from_pdf = pdf_map[model_upper]
            if not c.get("sensor") or c.get("sensor") in ("", "背照式BSI", "背照式 BSI"):
                c["sensor"] = sensor_from_pdf
                vendor = _guess_vendor(sensor_from_pdf)
                if vendor:
                    c["chip_vendor_guess"] = vendor
                fixed_count += 1

    print(f"\nFixed {fixed_count} sensors from PDF map")

    # Save to clean_v2
    out_path = CLEAN_DIR / "hikrobot_v2_cameras.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(cameras, f, ensure_ascii=False, indent=2)
    print(f"\nSaved {len(cameras)} cameras to {out_path}")


if __name__ == "__main__":
    main()
