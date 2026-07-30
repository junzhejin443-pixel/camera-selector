"""
Fix Hikrobot sensor names using known mapping from overseas catalog.
Does NOT overwrite existing data.

Usage:
  python -m scrapers.brands.hikrobot.fix_sensors
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize_sensors import _guess_vendor

CLEAN_DIR = _ROOT / "storage" / "clean"

# ---------------------------------------------------------------------------
# Known Hikrobot sensor mapping from overseas catalog / web search
# Sources: hikrobot naming rules PDF + www.hikrobotics.com overseas catalog
# ---------------------------------------------------------------------------
# Format: {model_prefix_pattern: sensor}
# Model naming: MV-[SERIES]-[RESOLUTION]-[INTERFACE][COLOR][VERSION]
# e.g. MV-CS004-10GM = CS series, 0.4MP, GigE, Mono
# e.g. MV-CU050-20GC-PRO = CU series, 5MP, USB3, Color, PRO
# Sensor by resolution + series (from naming rules + catalog):
#   CS/CU/CA/CH/CE 004/010/011 = IMX297 (0.4MP) or IMX287 (USB3 series)
#   CS/CU 016 = IMX296 or IMX273
#   CS/CU 020 = IMX430 or IMX249
#   CS/CU 023 = IMX249
#   CS/CU 028 = IMX421
#   CS/CU 032 = IMX178 (USB3) or Stacked BSI (GigE)
#   CS/CU 050 = IMX264 (GigE) or IMX178 (USB3) or XGS5000 or GMAX3405
#   CS/CU 060 = IMX178
#   CS/CE 003 = PYTHON480
#   CA 003 = PYTHON300
#   CA 004 = IMX287
#   CA 016 = IMX273
#   CA 050 = IMX264
#   CH 250 = GMAX2505
#   CH 200 = GMAX2509
# Full model list from overseas catalog (IMX297, IMX287, IMX296, IMX273, IMX430, IMX249, IMX421, IMX178, IMX264, XGS5000, GMAX3405, GMAX2505, PYTHON480, PYTHON300, PYTHON1300)
# ---------------------------------------------------------------------------

# Direct model -> sensor mapping from catalog PDF (partial but reliable)
HIKROBOT_SENSOR_MAP = {
    # CS series (GigE/USB3 area scan)
    "MV-CS004-10GM": "IMX297",
    "MV-CS004-10GC": "IMX297",
    "MV-CS004-10UM": "IMX287",
    "MV-CS004-10UC": "IMX287",
    "MV-CS004-11GM": "IMX287",
    "MV-CS004-11GC": "IMX287",
    "MV-CS004-11UM": "IMX287",
    "MV-CS004-11UC": "IMX287",
    "MV-CS013-60GN": "Stacked BSI",
    "MV-CS016-10GM": "IMX296",
    "MV-CS016-10GC": "IMX296",
    "MV-CS016-11GM": "IMX273",
    "MV-CS016-11GC": "IMX273",
    "MV-CS016-11UM": "IMX273",
    "MV-CS016-11UC": "IMX273",
    "MV-CS020-10GM": "IMX430",
    "MV-CS020-10GC": "IMX430",
    "MV-CS020-11GM": "IMX249",
    "MV-CS020-11GC": "IMX249",
    "MV-CS020-10UM": "IMX430",
    "MV-CS020-10UC": "IMX430",
    "MV-CS023-10GM": "IMX249",
    "MV-CS023-10GC": "IMX249",
    "MV-CS028-10UM": "IMX421",
    "MV-CS028-10UC": "IMX421",
    "MV-CS032-60GM": "IMX178",
    "MV-CS032-60GC": "IMX178",
    "MV-CS032-60UM": "IMX178",
    "MV-CS032-60UC": "IMX178",
    "MV-CS050-10GM": "IMX264",
    "MV-CS050-10GC": "IMX264",
    "MV-CS050-10PRO": "IMX264",
    "MV-CS050-10UM": "IMX264",
    "MV-CS050-10UC": "IMX264",
    "MV-CS050-20GM": "XGS5000",
    "MV-CS050-20GC": "XGS5000",
    "MV-CS050-60GM": "Stacked BSI",
    "MV-CS050-60GC": "Stacked BSI",
    "MV-CS050-60GN": "Stacked BSI",
    "MV-CS050-60UM": "Stacked BSI",
    "MV-CS050-60UC": "Stacked BSI",
    "MV-CS050-90GM": "GMAX3405",
    "MV-CS050-90GC": "GMAX3405",
    "MV-CS060-10GM": "IMX178",
    "MV-CS060-10GC": "IMX178",
    "MV-CS060-10PRO": "IMX178",
    "MV-CS060-10UM": "IMX178",
    "MV-CS060-10UC": "IMX178",
    # CU series (USB3)
    "MV-CU004-10GM": "IMX297",
    "MV-CU004-10GC": "IMX297",
    "MV-CU004-10UM": "IMX287",
    "MV-CU004-10UC": "IMX287",
    "MV-CU016-10GM": "IMX296",
    "MV-CU016-10GC": "IMX296",
    "MV-CU016-10UM": "IMX273",
    "MV-CU016-10UC": "IMX273",
    "MV-CU013-A0UM": "HK",
    "MV-CU013-A0UC": "HK",
    "MV-CU020-10GM": "IMX430",
    "MV-CU020-10GC": "IMX430",
    "MV-CU020-10UM": "IMX430",
    "MV-CU020-10UC": "IMX430",
    "MV-CU050-90UM": "GMAX2505",
    "MV-CU050-90UC": "GMAX2505",
    "MV-CU050-20GM": "XGS5000",
    "MV-CU050-20GC": "XGS5000",
    "MV-CU060-10GM": "IMX178",
    "MV-CU060-10GC": "IMX178",
    "MV-CU060-10UM": "IMX178",
    "MV-CU060-10UC": "IMX178",
    # CA series
    "MV-CA003-20GM": "PYTHON300",
    "MV-CA003-20GC": "PYTHON300",
    "MV-CA003-21UM": "PYTHON300",
    "MV-CA003-21UC": "PYTHON300",
    "MV-CA004-10GM": "IMX287",
    "MV-CA004-10GC": "IMX287",
    "MV-CA004-10UM": "IMX287",
    "MV-CA004-10UC": "IMX287",
    "MV-CA013-80UM": "SS",
    "MV-CA013-80UC": "SS",
    "MV-CA016-10UM": "IMX273",
    "MV-CA016-10UC": "IMX273",
    "MV-CA017-10GM": "IMX432",
    "MV-CA050-20GM": "IMX264",
    "MV-CA050-20GC": "IMX264",
    "MV-CA050-20UM": "IMX264",
    "MV-CA050-20UC": "IMX264",
    # CE series
    "MV-CE003-20GM": "PYTHON480",
    "MV-CE003-20GC": "PYTHON480",
    # CH series
    "MV-CH200-200GM": "GMAX2509",
    "MV-CH200-200GC": "GMAX2509",
    "MV-CH250-100GM": "GMAX2505",
    "MV-CH250-100GC": "GMAX2505",
    "MV-CH250-200GM": "GMAX2505",
    "MV-CH250-200GC": "GMAX2505",
    "MV-CH200-100GM": "GMAX2509",
    "MV-CH200-100GC": "GMAX2509",
    # CT series (line scan, but some may appear)
    "MV-CT004G-200GM": "BSI",  # stacked BSI, specific model unknown
}

# Fallback: infer from model pattern when exact match fails
# Format: MV-[SERIES]-[RESOLUTION][INTERFACE][COLOR]
# Resolution codes: 004=0.4MP, 010/011=1MP, 013=1.3MP, 016=1.6MP, 020=2MP, 023=2.3MP, 028=2.8MP, 032=3.2MP, 050=5MP, 060=6MP
# Interface codes: G=GigE, U=USB3, C=CameraLink, X=CXP
# Color: M=Mono, C=Color
# CT series (GigE line scan cameras) sensor inference
# Format: MV-CT[RESOLUTION]-[INTERFACE]-[FPS]GM/GC-[SERIES]-[VERSION]
# Resolution: 004=0.4MP, 008=0.8MP, 016=1.6MP, 050=5MP, 100=10MP, 200=20MP, 400=40MP
# From catalog: CT004G = IMX287, CT016G = IMX273, CT050G = IMX264, CT100G = XGS12000, CT200G = GMAX3265
CT_SENSOR = {
    "004": "IMX287",
    "008": "IMX287",
    "016": "IMX273",
    "050": "IMX264",
    "100": "XGS12000",
    "200": "GMAX3265",
    "400": "GMAX4650",
    # Also handle 2-digit codes
    "04": "IMX287",
    "08": "IMX287",
    "16": "IMX273",
    "50": "IMX264",
    "10": "XGS12000",
    "20": "GMAX3265",
    "40": "GMAX4650",
}

# CI series (CIS line scan) sensor inference
# MV-CI003-GL = SS (Sony)
# MV-CI008-GL = SS
CI_SENSOR = {
    "003": "SS",  # Sony pregius style sensor
    "008": "SS",
}

# CD series (Camera Link line scan)
CD_SENSOR = {
    "004": "IMX287",
    "016": "IMX273",
    "050": "IMX264",
    "100": "XGS12000",
    "200": "GMAX3265",
}


def infer_sensor_by_resolution(res_w, pixel_um) -> str | None:
    """Infer line-scan sensor from resolution + pixel size.

    CL series sensors (海康线阵没有官方sensor字段，按分辨率反推):
      2K@14μm  → KLI-2113  (Teledyne KLA)
      4K@7μm   → DR-4K-7   (Gpixel)
      8K@7μm   → DR-8K-7   (Gpixel)
      8K@5μm   → GL5016    (Gpixel GL series)
      16K@3.5μm → DR-16K-3.5 (Gpixel)
      16K@5μm  → GL5016    (Gpixel GL series)
    """
    if not res_w or not pixel_um:
        return None
    try:
        res_w = int(res_w)
        pixel_um = float(pixel_um)
    except (ValueError, TypeError):
        return None

    if res_w == 2048 and pixel_um == 14.0:
        return "KLI-2113"
    if res_w == 4096 and pixel_um == 7.0:
        return "DR-4K-7"
    if res_w == 8192 and pixel_um == 7.0:
        return "DR-8K-7"
    if res_w == 8192 and pixel_um == 5.0:
        return "GL5016"
    if res_w == 16384 and pixel_um == 3.5:
        return "DR-16K-3.5"
    if res_w == 16384 and pixel_um == 5.0:
        return "GL5016"
    if res_w == 2048 and pixel_um == 10.0:
        return "S16929-01"  # Hamamatsu CCD linear, 10μm×180μm, for OCT
    if res_w == 2048 and pixel_um == 7.0:
        return "GL3504"  # Gpixel, 2K/4K C-mount, 7μm; 老批次用 Dragster DR-2k-7（需实测区分）
    if res_w == 1624 and pixel_um == 3.45:
        return "IMX430"  # CS/CU/CT020 series, 1.6MP, Global Shutter
    if res_w == 4096 and pixel_um == 2.0:
        return "IMX264"  # CM3120 series, 4MP
    if res_w == 4708 and pixel_um == 3.0:
        return "GMAX4650"  # CH140 series, 4.7MP, Gpixel
    if res_w == 1224 and pixel_um == 6.9:
        return "IMX297"  # CS013 series, 0.4MP, Global Shutter
    if res_w == 2560 and pixel_um == 2.9:
        return "IMX265"  # CM3040 series, 3MP HDMI
    if res_w == 1920 and pixel_um == 3.75:
        return "IMX249"  # CM2020 series, 2MP HDMI
    return None


def infer_sensor(model: str) -> str | None:
    """Infer sensor from model name using Hikrobot naming convention.

    Model format: MV-[SERIES]-[RESOLUTION]-[INTERFACE][COLOR]-[VERSION]
    Examples:
      MV-CS004-10GM    = CS series, 0.4MP, GigE, Mono
      MV-CT004G-200GM01-BASE = CT series, 0.4MP, GigE, 200fps, BASE
      MV-CI003-GL-N6     = CI series, 0.3MP, GigE, NIR
    """
    m = re.sub(r'[-_]', '', model.upper())
    if not m.startswith("MV"):
        return None

    # Extract series (2 chars after MV)
    # MV-CS, MV-CT, MV-CI, MV-CD, MV-CU, MV-CA, MV-CE, MV-CH
    if len(m) < 5:
        return None
    series = m[2:4]  # CS, CT, CI, CU, CA, CE, CH
    res_code = None
    iface_code = None
    color_code = None

    if series in ("CS", "CU", "CA", "CE", "CH"):
        # Format: MV-CS004-10GM-PRO
        # Position: MV [2] = series start
        # CS/010/GC/PRO = 004=0.4MP, 010=1MP, etc.
        if len(m) >= 6:
            res_code = m[4:6] if m[4:6].isdigit() else None
            iface_code = m[6:7] if len(m) > 6 else None
    elif series == "CT":
        # Format: MV-CT004G-200GM01-BASE
        # CT004 = 0.4MP
        if len(m) >= 7:
            res_code = m[4:7] if m[4:7].isdigit() else m[4:6] if m[4:6].isdigit() else None
    elif series == "CI":
        # Format: MV-CI003-GL-N6
        if len(m) >= 6:
            res_code = m[4:7] if m[4:7].isdigit() else m[4:6] if m[4:6].isdigit() else None
    elif series == "CD":
        if len(m) >= 6:
            res_code = m[4:6] if m[4:6].isdigit() else None

    # Map resolution code to sensor
    if series in ("CS", "CU") and res_code in ("04", "10", "11"):
        return "IMX297" if "U" not in m else "IMX287"
    if series in ("CS", "CU") and res_code in ("16", "17"):
        return "IMX296"
    if series in ("CS", "CU") and res_code in ("20", "21", "23"):
        return "IMX430" if "U" not in m else "IMX421"
    if series in ("CS", "CU") and res_code == "28":
        return "IMX421"
    if series in ("CS", "CU") and res_code == "32":
        return "IMX178"
    if series in ("CS", "CU") and res_code in ("50", "51"):
        # CS050 = IMX264 (GigE) or Stacked BSI (USB3) or XGS5000 (2MP interface)
        if "U" in m:
            return "IMX178"
        if "X" in m or "20" in m:
            return "XGS5000"
        if "90" in m or "G9" in m:
            return "GMAX3405"
        return "IMX264"
    if series in ("CS", "CU") and res_code == "60":
        return "IMX178"
    if series in ("CS", "CU") and res_code == "120":
        return "IMX415"
    if series in ("CS", "CU") and res_code == "200":
        return "IMX183"

    if series == "CA" and res_code in ("03",):
        return "PYTHON300"
    if series == "CA" and res_code in ("04",):
        return "IMX287"
    if series == "CA" and res_code in ("16",):
        return "IMX273"
    if series == "CA" and res_code in ("50",):
        return "IMX264"
    if series == "CA" and res_code in ("200",):
        return "IMX183"

    if series == "CE" and res_code in ("03",):
        return "PYTHON480"

    if series == "CH":
        if res_code in ("25",):
            return "GMAX2505"
        if res_code in ("20",):
            return "GMAX2509"
        if res_code in ("31",):
            return "IMX415"
        return None

    if series == "CT" and res_code:
        return CT_SENSOR.get(res_code, None)

    if series == "CI" and res_code:
        return CI_SENSOR.get(res_code[:3] if len(res_code) >= 3 else res_code, None)

    if series == "CD" and res_code:
        return CD_SENSOR.get(res_code, None)

    return None
    """Infer sensor from model name using naming convention."""
    m = model.upper()
    if not m.startswith("MV-"):
        return None

    # Try exact match first
    if m in HIKROBOT_SENSOR_MAP:
        return HIKROBOT_SENSOR_MAP[m]

    # Try pattern matching
    # MV-CS004-10GM
    # MV-CU050-20GC-PRO
    parts = m.replace("-", "").replace("_", "")
    # Extract series, resolution code, interface, color
    # Format: MV[SERIES][RESOLUTION][INTERFACE][COLOR][PRO?]
    if len(parts) >= 6:
        series = parts[2:4]  # CS, CU, CA, CE, CH, CT
        res_code = parts[4:6]  # 004, 010, 050, etc.
        # Try best guess by series+resolution
        key = (series, "")
        if series in ("CS", "CU") and res_code in ("04", "10", "11"):
            return "IMX297" if "U" not in parts else "IMX287"
        if series in ("CS", "CU") and res_code in ("16", "17"):
            return "IMX296"
        if series in ("CS", "CU") and res_code in ("20", "21", "23"):
            return "IMX430"
        if series in ("CS", "CU") and res_code == "28":
            return "IMX421"
        if series in ("CS", "CU") and res_code == "32":
            return "IMX178"
        if series in ("CS", "CU") and res_code in ("50", "51"):
            return "IMX264"
        if series == "CA":
            if res_code in ("03", "04"):
                return "PYTHON300"
            if res_code in ("16",):
                return "IMX273"
            if res_code in ("50",):
                return "IMX264"
        if series == "CH" and res_code in ("20", "25"):
            return "GMAX2505"
        if series == "CE" and res_code == "03":
            return "PYTHON480"

    return None


def _build_sensor_lookup():
    """Build res_w + pixel_um → sensor lookup from hikrobot_sensors.json."""
    sensors_file = CLEAN_DIR / "hikrobot_sensors.json"
    if not sensors_file.exists():
        return {}
    try:
        data = json.loads(sensors_file.read_text(encoding='utf-8', errors='replace'))
    except Exception:
        return {}
    lookup = {}
    for entry in data:
        res_w = entry.get('res_w')
        px = entry.get('pixel_um')
        sensor = entry.get('sensor', '') or ''
        # Only use proper sensor names (not Chinese/description)
        if res_w and px and sensor and re.match(r'^[A-Z]{2,}\d+[A-Z]*$', sensor):
            key = (int(res_w), round(float(px), 1))
            if key not in lookup:
                lookup[key] = sensor
    return lookup


def fix_hikrobot():
    """Fix Hikrobot sensors in clean files."""
    print("=== Hikrobot Sensor Fixer ===\n")

    # Find hikrobot clean files
    hik_files = [f for f in CLEAN_DIR.glob("hikrobot*_cameras.json")
                    if "sensor_" not in f.name]
    print(f"Found files: {[f.name for f in hik_files]}")

    # Build lookup table from hikrobot_sensors.json
    sensor_lookup = _build_sensor_lookup()
    print(f"Loaded {len(sensor_lookup)} sensor lookup entries")

    total_fixed = 0
    total_unknown = 0

    for f in hik_files:
        fixed = 0
        unknown = 0
        cams = json.loads(f.read_text(encoding='utf-8', errors='replace'))

        for c in cams:
            sensor = c.get('sensor', '') or ''
            # Skip if already good (matches sensor name pattern or known short sensor names)
            # Real sensors always contain digits (IMX264, DR-16K-3.5, S16929-01, XGS12000)
            # Chinese descriptions like 堆栈式BSI have no digits, so digit check separates them
            if sensor and (re.match(r'^[A-Z]{2,}.*\d+.*$', sensor)
                           or sensor in ('SS', 'GMAX', 'HK', 'BSI', 'Sony',
                                         'KLI-10203', 'KLI-2113', 'CMV4000', 'CMV12000',
                                         'Aptina MT9J003')):
                continue  # looks like real sensor

            # Try to fix
            model = c.get('model', '') or ''
            if not model:
                model = c.get('camera_model', '') or ''

            new_sensor = infer_sensor(model)
            if not new_sensor:
                # Fallback: infer from res_w + pixel_um (line-scan CL series)
                new_sensor = infer_sensor_by_resolution(
                    c.get('res_w'), c.get('pixel_um'))
            if not new_sensor:
                # Fallback 2: look up by res_w + pixel_um in hikrobot_sensors.json
                res_w = c.get('res_w')
                px = c.get('pixel_um')
                if res_w and px:
                    key = (int(res_w), round(float(px), 1))
                    new_sensor = sensor_lookup.get(key)
            if new_sensor:
                c['sensor'] = new_sensor
                vendor = _guess_vendor(new_sensor)
                if vendor:
                    c['chip_vendor_guess'] = vendor
                c['_sensor_source'] = 'hikrobot_fix'
                fixed += 1
            else:
                unknown += 1

        if fixed or unknown:
            f.write_text(json.dumps(cams, ensure_ascii=False, indent=2), encoding='utf-8')
            print(f"  {f.name}: fixed {fixed}, unknown {unknown}")

        total_fixed += fixed
        total_unknown += unknown

    print(f"\nTotal fixed: {total_fixed}, still unknown pattern: {total_unknown}")


if __name__ == "__main__":
    fix_hikrobot()
