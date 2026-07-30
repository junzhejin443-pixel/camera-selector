"""
Clean up non-standard sensor names in per-brand clean JSONs.

Applies a comprehensive normalization to the `sensor` field:
  - Strip vendor prefixes ('Sony IMX174' -> 'IMX174', 'ams CMV2000' -> 'CMV2000')
  - Normalize PYTHON series ('PYTHON 1300', 'PYTHON-1300', 'PYTHON1300' -> 'PYTHON1300')
  - Normalize KAI / KLI (always uppercase, dashes OK)
  - Normalize Gpixel 'DR-4K-7' style
  - Map chip_vendor_guess from sensor (Sony/onsemi/Gpixel/ams/e2v/etc.)
  - Normalize Chinese/English equivalents (背照式 -> BSI, etc.)

Usage:
  python -m scrapers.lib.normalize_sensors              # normalize all
  python -m scrapers.lib.normalize_sensors --brand xxx   # single brand
  python -m scrapers.lib.normalize_sensors --dry-run     # preview only
  python -m scrapers.lib.normalize_sensors --report       # show before/after
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

CLEAN = _ROOT / "storage" / "clean"


# ---------------------------------------------------------------------------
# Vendor prefix stripping
# ---------------------------------------------------------------------------
_VENDOR_PREFIX_RE = re.compile(
    r"^(?:Sony|onsemi|Gpixel|ams(?:/CMOSIS)?|Teledyne\s+e2v|Teledyne\s+DALSA|"
    r"Canon|Sharp|Alexima|Luxima|Forza|Toshiba|OmniVision|OVT|STMicro|STM|"
    r"ON\s*Semi|ams\s+OSRAM|CMOSIS)\s+",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Per-series normalization patterns
# ---------------------------------------------------------------------------
def _norm_python(s: str) -> str | None:
    """Normalize PYTHON series: 'PYTHON 1300', 'PYTHON-12K', 'PYTHON 25K' etc."""
    m = re.match(r"^PYTHON[\s\-]?(\d+K?)$", s, re.IGNORECASE)
    if m:
        return "PYTHON" + m.group(1).upper()
    return None


def _norm_xgs(s: str) -> str | None:
    """XGS 8000 / XGS-12000 -> XGS8000 / XGS12000"""
    m = re.match(r"^XGS[\s\-]?(\d+)$", s, re.IGNORECASE)
    if m:
        return "XGS" + m.group(1)
    return None


def _norm_kai(s: str) -> str | None:
    """KAI-02050 / KAI 02050 -> KAI-02050"""
    m = re.match(r"^KAI[\s\-]?(\d+)$", s, re.IGNORECASE)
    if m:
        return "KAI-" + m.group(1)
    return None


def _norm_kli(s: str) -> str | None:
    """KLI-10203 / KLI 10203 -> KLI-10203"""
    m = re.match(r"^KLI[\s\-]?(\d+)$", s, re.IGNORECASE)
    if m:
        return "KLI-" + m.group(1)
    return None


def _norm_mt(s: str) -> str | None:
    """MT9P031 / MT9-P031 / MT9P 031 -> MT9P031"""
    m = re.match(r"^MT9[\s\-]?([A-Z]?\d+)$", s, re.IGNORECASE)
    if m:
        return "MT9" + m.group(1)
    return None


def _norm_noip(s: str) -> str | None:
    m = re.match(r"^NOIP[\s\-]?(\w+)$", s, re.IGNORECASE)
    if m:
        return "NOIP" + m.group(1)
    return None


def _norm_cypress(s: str) -> str | None:
    """CYPRESS/CYIBCRM model pattern"""
    m = re.match(r"^CYI?[\s\-]?(\w+)$", s, re.IGNORECASE)
    if m:
        return "CY" + m.group(1)
    return None


def _norm_lupa(s: str) -> str | None:
    """LUPA1300-2 / LUPA 1300-2 / LUPA1300 -> LUPA1300-2"""
    m = re.match(r"^LUPA[\s\-]?(\d+)(?:[\s\-](\d+))?$", s, re.IGNORECASE)
    if m:
        if m.group(2):
            return "LUPA" + m.group(1) + "-" + m.group(2)
        return "LUPA" + m.group(1)
    return None


def _norm_dr(s: str) -> str | None:
    """ams Dragster DR-4K-7 / DR-8K-7 / DR-16K-3.5 / DR-2x8k-7"""
    s_clean = re.sub(r"^AMS?\s+", "", s, flags=re.IGNORECASE).strip()
    if not re.match(r"^DR", s_clean, re.IGNORECASE):
        return None
    # Strip any leading separators from s_clean[2:] (handles DR-... -> DR-...)
    rest = re.sub(r"^[\s\-]+", "", s_clean[2:]).upper()
    if rest:
        return "DR-" + re.sub(r"[\s]+", "-", rest)
    return "DR"


def _norm_gobi(s: str) -> str | None:
    """Gobi-640 / Gobi 640 -> GOBI-640 (Xenics SWIR series)"""
    m = re.match(r"^Gobi[\s\-]?(\d+)$", s, re.IGNORECASE)
    if m:
        return "GOBI" + m.group(1)
    return None


def _norm_aptina(s: str) -> str | None:
    """Aptina / Aptina MT9P031 -> APTINA"""
    if re.match(r"^Aptina$", s, re.IGNORECASE):
        return "APTINA"
    return None


# ---------------------------------------------------------------------------
# Main normalization
# ---------------------------------------------------------------------------
def normalize_sensor(raw: str | None) -> tuple[str | None, str | None]:
    """Normalize a sensor string. Returns (sensor, chip_vendor_guess).

    - Cleans non-standard formats
    - Detects vendor from sensor PNs (when no vendor was set)
    - Returns None, None for invalid inputs
    """
    if not raw or not str(raw).strip():
        return None, None

    s = str(raw).strip()

    # Quick rejections
    if s in {"-", "/", "—", ""}:
        return None, None

    # Generic type-only strings (not specific sensor models)
    TYPE_ONLY = {
        "CMOS", "CCD", "sCMOS", "BSI CMOS", "BSI sCMOS", "BSI sCMOS TDI",
        "BSI", "Global Shutter CMOS", "Rolling Shutter CMOS",
        "InGaAs", "InGaAs SWIR", "SWIR", "Custom CMOS", "Custom CCD",
        "Custom BSI sCMOS", "Intensified CCD", "Intensified sCMOS",
        "TDI CMOS", "TDI", "Back-Illuminated Scientific CMOS",
        "Back-illuminated sCMOS", "Back-thinned type",
        "线扫", "线阵", "面阵",
        "Custom_HS_CMOS_VIT", "Custom_HS_CMOS_1MP", "Custom_HS_CMOS_2MP",
        "Custom_HS_CMOS_4MP", "Custom_HS_CMOS_5MP", "Custom_HS_CMOS_4K",
        "Custom_HS_CMOS_3MP", "Custom_BSI_CMOS_16um", "Custom_BSI_CMOS_20um",
        "Custom_HS_CMOS_10um", "Custom_HS_CMOS_PROMON", "Custom_HS_CMOS_PRI",
        "Custom_HS_CMOS_CCM", "Custom_HS_CMOS_Os", "Custom_HS_CMOS_XSM",
        "Custom_HS_CMOS_MotionPro", "Custom_HS_CMOS",
        "Custom_AST_CMOS_3MP", "Custom_HS_CMOS_VIT",
        "Custom_41um_sCMOS", "Custom_HS_CMOS_11um",
        "Teledyne e2v CCD", "Vieworks Hybrid TDI",
        "Brigates_16K_TDI", "BSI sCMOS TDI", "ECCD/TDI",
        "line-scan-2d", "line-scan-3d",
        "DR-2K-7", "DR-4K-7", "DR-8K-7", "DR-16K-3.5",  # kept as standard
        "GSPRINT_CUSTOM_28um",
    }
    if s in TYPE_ONLY:
        return s, None  # keep as-is, don't fabricate

    # Try series-specific normalizers first (most precise)
    for fn in (_norm_python, _norm_xgs, _norm_kai, _norm_kli,
               _norm_mt, _norm_noip, _norm_cypress,
               _norm_lupa, _norm_dr, _norm_gobi, _norm_aptina):
        result = fn(s)
        if result:
            return result, _guess_vendor(result)

    # Strip vendor prefix
    cleaned = _VENDOR_PREFIX_RE.sub("", s).strip()

    # If cleaned differs, use it
    if cleaned and cleaned != s:
        # Check if cleaned looks like a real chip PN
        if re.search(r"[A-Z0-9][\w\-]+", cleaned) and len(cleaned) <= 30:
            return cleaned, _guess_vendor(cleaned)

    # Upper-case if looks like a PN (has letters+numbers, no spaces)
    if " " not in s and "/" not in s and re.search(r"[A-Za-z]\w*\d", s):
        upper = s.upper().strip()
        if upper != s:
            return upper, _guess_vendor(upper)

    return s, _guess_vendor(s)


# ---------------------------------------------------------------------------
# Vendor inference
# ---------------------------------------------------------------------------
def _guess_vendor(sensor: str) -> str | None:
    """Map sensor PN to chip vendor."""
    if not sensor:
        return None
    s = sensor.upper().replace(" ", "").replace("-", "")
    rules: list[tuple[str, str]] = [
        # Sony
        (r"^IMX\d", "Sony"),
        (r"^ISX\d", "Sony"),
        (r"^ICX\d", "Sony"),
        (r"^ISG\d", "Sony"),
        (r"^MN\d", "Sony"),
        # OmniVision (豪威/韦尔)
        (r"^OV\d", "OmniVision"),
        (r"^OS\d", "OmniVision"),
        # GalaxyCore (格科微)
        (r"^GC\d", "GalaxyCore"),
        (r"^GT\d", "GalaxyCore"),
        # SmartSens (思特威)
        (r"^SC031", "SmartSens"),
        (r"^SC\d{4}", "SmartSens"),
        (r"^SC[A-Z]\d{3}", "SmartSens"),
        (r"^SC532", "SmartSens"),
        (r"^SC1200", "SmartSens"),
        (r"^SC136", "SmartSens"),
        (r"^SC235", "SmartSens"),
        (r"^SC965", "SmartSens"),
        # onsemi
        (r"^PYTHON", "onsemi"),
        (r"^AR\d", "onsemi"),
        (r"^XGS\d", "onsemi"),
        (r"^KAI\d", "onsemi/KAI"),
        (r"^KLI\d", "onsemi/Kodak"),
        (r"^MT9\d", "onsemi"),
        (r"^NOIP", "onsemi"),
        (r"^CY", "onsemi/Cypress"),
        (r"^LUPA\d", "onsemi/Kodak"),
        # Gpixel (长光辰芯)
        (r"^GMAX", "Gpixel"),
        (r"^GSENSE", "Gpixel"),
        (r"^GSPRINT", "Gpixel"),
        (r"^GL\d", "Gpixel"),
        (r"^GLT\d", "Gpixel"),
        (r"^GLUX", "Gpixel"),
        (r"^GP\d", "Gpixel"),
        # ams/CMOSIS
        (r"^DR\d", "ams"),
        (r"^CMV", "ams/CMOSIS"),
        (r"^CHR", "ams/CMOSIS"),
        # Teledyne e2v
        (r"^EV\d", "Teledyne e2v"),
        (r"^EV2S", "Teledyne e2v"),
        (r"^CCD\d", "Teledyne e2v"),
        (r"^ELIIXA", "Teledyne e2v"),
        (r"^UNIIQA", "Teledyne e2v"),
        (r"^SCG\d", "e2v"),
        # Chromasens
        (r"^VITA", "Chromasens"),
        # SCD
        (r"^SCD\s", "SCD"),
        # Alexima
        (r"^LUX\d", "Alexima"),
        (r"^AM\d", "Alexima"),
        # RGBIC
        (r"^A\d", "RGBIC"),
        # Himax
        (r"^HMX", "Himax"),
        # CISTA
        (r"^CISTA", "CISTA"),
        # 成都微光集电
        (r"^WG\d", "成都微光集电"),
        # Other
        (r"^E2V$", "Teledyne e2v"),
        (r"^SENSOR", "Unknown"),
        # Dahua internal codes
        (r"^SS$", "Sony"),
        (r"^HR$", "Sony"),
        # Specific sensor models
        (r"^OG05C", "OmniVision"),
        (r"^OG02C", "OmniVision"),
        (r"^OG03A", "OmniVision"),
        (r"^E2525A", "Sony"),
        (r"^PV4209K", "Pixelplus"),
        (r"^MT9P031", "onsemi"),
        (r"^MT9J003", "onsemi"),
        (r"^MT9\d", "onsemi"),
        (r"^EV2S67MB", "Teledyne e2v"),
        (r"^CANON$", "Canon"),
        (r"^INGAAS", "InGaAs"),
        (r"^SWIR", "InGaAs"),
        # Thermal / LWIR chip vendors
        (r"^FLIR", "Teledyne FLIR"),
        (r"^BOSON", "Teledyne FLIR"),
        (r"^LEPTON", "Teledyne FLIR"),
        (r"^ULIS", "Lynred"),
        (r"^SOFRADIR", "Lynred"),
        (r"^ATOM\s", "Lynred"),         # Atom T320 = ULIS/Lynred
        (r"^ATTO\d", "Lynred"),          # ATTO640, ATTO320
        (r"^PICO\d", "Lynred"),          # Pico640, Pico384
        (r"^YOCTO\d", "Lynred"),        # YOCTO1024
        (r"^BIRD\d", "SCD"),             # Bird 640 = SCD
        (r"^PELICAN", "SCD"),
        (r"^MICRO\d", "MicroSensor"),
        (r"^A3\d{3}", "Canon"),        # Canon sensor
        # Chinese thermal
        (r"^海康", "Hikrobot"),
        (r"^大华", "Dahua"),
        (r"^高德红外", "Guide Infrared"),
        (r"^大立科技", "Dali Technology"),
        (r"^武汉高德", "Guide Infrared"),
        (r"^FOTRIC", "Fotric"),
        (r"^巨哥电子", "Magichand"),
        # Chinese sensor tech descriptions
        (r"^背照式", "Back-illuminated"),
        (r"^堆栈式", "Stacked"),
        (r"^前照式", "Front-illuminated"),
        (r"^BSI", "BSI"),
        (r"^堆叠式", "Stacked"),
        (r"^背照", "BSI"),
        (r"^全局快门", "Global Shutter"),
        (r"^卷帘快门", "Rolling Shutter"),
        (r"^行交叠HDR", "HDR"),
        (r"^DOL.HDR", "HDR"),
        # Chinese names
        (r"^奇景", "Himax"),
        (r"^思特威", "SmartSens"),
        (r"^豪威", "OmniVision"),
        (r"^长光辰芯", "Gpixel"),
        (r"^晶相", "SOI"),
        (r"^原相", "PixArt"),
    ]
    for pat, vendor in rules:
        if re.match(pat, s):
            return vendor
    return None


# ---------------------------------------------------------------------------
# Bulk operations
# ---------------------------------------------------------------------------
def normalize_file(json_path: Path, *, dry_run: bool = False) -> dict[str, Any]:
    if not json_path.exists():
        return {"file": str(json_path), "ok": False, "error": "not_found"}
    cameras = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(cameras, list):
        return {"file": str(json_path), "ok": False, "error": "not_a_list"}

    changes: list[tuple[str, str]] = []  # (old, new)
    for cam in cameras:
        old = cam.get("sensor")
        if not old:
            continue
        new_sensor, new_vendor = normalize_sensor(old)
        if new_sensor != old:
            changes.append((old, new_sensor))
            cam["sensor"] = new_sensor
            if new_vendor and (not cam.get("chip_vendor_guess")
                                or cam.get("chip_vendor_guess") in {"-", "Unknown", ""}):
                cam["chip_vendor_guess"] = new_vendor
                cam["_sensor_source"] = "normalize_cleaned"

    if changes and not dry_run:
        json_path.write_text(
            json.dumps(cameras, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "file": str(json_path),
        "ok": True,
        "total": len(cameras),
        "changed": len(changes),
        "samples": changes[:10],
    }


def discover_files() -> list[Path]:
    files = []
    for p in sorted(CLEAN.glob("*_cameras.json")):
        if "ALL_" in p.name or "sensor_" in p.name:
            continue
        files.append(p)
    return files


def normalize_all(*, dry_run: bool = False, brand: str | None = None) -> dict[str, Any]:
    if brand:
        path = CLEAN / f"{brand}_cameras.json"
        if not path.exists():
            path = CLEAN / f"{brand}_linescan_cameras.json"
        if not path.exists():
            return {"error": f"brand {brand} not found"}
        files = [path]
    else:
        files = discover_files()

    grand_total = 0
    grand_changed = 0
    for p in files:
        report = normalize_file(p, dry_run=dry_run)
        if report.get("ok") and report.get("changed"):
            print(f"  {p.name}: {report['changed']} changed (of {report['total']})")
            for old, new in report.get("samples", [])[:3]:
                print(f"    '{old}' -> '{new}'")
            grand_total += report["total"]
            grand_changed += report["changed"]
        elif report.get("ok"):
            grand_total += report["total"]

    print(f"\nTotal: {grand_changed} cameras normalized")
    return {"changed": grand_changed, "total": grand_total, "files": len(files)}


def report_non_standard() -> None:
    """Show all unique sensor names + counts in master catalog."""
    from collections import Counter
    master = CLEAN / "ALL_cameras_list.json"
    if not master.exists():
        print("Master not found, run build_master_catalog first")
        return
    d = json.loads(master.read_text(encoding="utf-8"))
    sensors = [c.get("sensor", "") for c in d if c.get("sensor")]
    counts = Counter(sensors)
    print(f"Total unique sensors: {len(counts)}")
    print(f"Total cameras with sensor: {sum(counts.values())}")
    print()
    # Show non-standard (containing spaces, lowercase, etc.)
    print("=== Non-standard formats ===")
    non_std = [(s, n) for s, n in counts.items()
               if any(c in s for c in ' _-/') or s != s.upper()]
    non_std.sort(key=lambda x: -x[1])
    for s, n in non_std:
        print(f"  [{s}] x{n}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Normalize sensor names in clean JSON")
    ap.add_argument("--brand", help="single brand slug")
    ap.add_argument("--dry-run", action="store_true", help="preview only")
    ap.add_argument("--report", action="store_true", help="show non-standard formats")
    args = ap.parse_args()

    if args.report:
        report_non_standard()
        return

    normalize_all(dry_run=args.dry_run, brand=args.brand)


if __name__ == "__main__":
    main()