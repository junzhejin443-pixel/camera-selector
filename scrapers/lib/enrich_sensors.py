"""
Centralized sensor (chip) enrichment for cameras missing the ``sensor`` field.

Strategies (tried in order):
  1. Parse known chip PN patterns from ``sensor_raw``
  2. Cross-reference against ``sensor_library.json`` by resolution + pixel_um
  3. Apply manual curated mappings from ``curated_sensors.json``

Usage:
  python -m scrapers.lib.enrich_sensors                  # enrich all brands
  python -m scrapers.lib.enrich_sensors --brand ioindustries
  python -m scrapers.lib.enrich_sensors --dry-run
  python -m scrapers.lib.enrich_sensors --report-only     # just print gap summary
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

from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"
SENSOR_LIB_PATH = CLEAN / "sensor_library.json"
CURATED_PATH = _ROOT / "storage" / "curated_sensors.json"

# ---------------------------------------------------------------------------
# Known chip PN regex — covers the industrial / scientific sensor landscape
# ---------------------------------------------------------------------------
_CHIP_PN_RE = re.compile(
    r"(?:"
    r"IMX[\w-]+|ISX[\w-]+|ICX[\w-]+|"              # Sony
    r"PYTHON\s*\w*[\w-]+|NOIP[\w-]+|MT9[\w-]+|"     # onsemi
    r"AR\d{4}[\w]*|"                                  # onsemi (AR0521 etc.)
    r"GMAX[\w-]+|GSENSE[\w-]+|GSPRINT[\w-]+|"        # Gpixel
    r"CMV\s*\d+[\w]*|CHR[\w-]+|"                     # ams/CMOSIS
    r"EV76[\w-]+|EV2S[\w-]+|LINCE[\w-]+|EMERALD[\w-]+|"  # e2v
    r"XGS\s*\d+[\w]*|KAI-\d+[\w]*|"                  # onsemi XGS / KAI
    r"LUX\d+[\w]*|AM\d+[\w]*|"                       # Alexima / Luxima
    r"RJ\d+[\w]*|120MX[\w]*|"                         # Sharp / Canon
    r"Forza\w*|"                                       # Vision Research custom (Phantom)
    r"SC\d+[\w]*"                                     # others
    r")",
    re.IGNORECASE,
)

# Patterns that mean "this is a sensor type, not a model number" — skip these
_TYPE_ONLY_RE = re.compile(
    r"^(CMOS|CCD|sCMOS|BSI\s*CMOS|Global\s*Shutter|Rolling\s*Shutter|"
    r"InGaAs|SWIR|FPA|Microbolometer|"
    r"Back[\s-]?(thinned|illuminated)|Front[\s-]?(illuminated)|"
    r"Custom\s*CMOS|Custom\s*CCD|"
    r"全局快门|卷帘快门|背照式|前照式|"
    r"CMOS[\s-]*TDI|TDI[\s-]*CMOS|"
    r"Gd[\s-]?scintillator|CsI[\s-]?[Ss]cintillator|scintillator|"
    r"X[\s-]?ray|Back[\s-]?thinned)\s*$",
    re.IGNORECASE,
)

# Common vendor prefix tokens to strip before extracting PN
_VENDOR_PREFIX_RE = re.compile(
    r"^(Sony|onsemi|Gpixel|ams|CMOSIS|Teledyne\s*e2v|Teledyne\s*DALSA|"
    r"Sharp|Canon|Alexima|Luxima|Forza|OmniVision|OVT|STMicro|STM)\s+",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Strategy 1: parse sensor PN from sensor_raw text
# ---------------------------------------------------------------------------
def parse_sensor_from_raw(sensor_raw: str | None) -> tuple[str | None, str | None]:
    """Try to extract a clean chip part number from raw sensor description text.

    Returns (sensor, chip_vendor) or (None, None).
    """
    if not sensor_raw or not sensor_raw.strip():
        return None, None

    raw = sensor_raw.strip()

    # Bail if it's just a type description
    if _TYPE_ONLY_RE.match(raw):
        return None, None

    # Strip known vendor prefix (e.g. "Sony IMX174" → "IMX174")
    cleaned = _VENDOR_PREFIX_RE.sub("", raw).strip()

    # Look for known chip PN patterns
    m = _CHIP_PN_RE.search(cleaned)
    if m:
        sensor = m.group(0).replace(" ", "").upper()
        # Normalise common munges
        sensor = re.sub(r"^(CMV)(\d+)", r"\1\2", sensor)  # "CMV 2000" → "CMV2000"
        sensor = re.sub(r"^(XGS)(\d+)", r"\1\2", sensor)  # "XGS 45000" → "XGS45000"
        sensor = re.sub(r"^(PYTHON)(\d+)", r"\1\2", sensor)
        vendor = guess_sensor_vendor(sensor)
        return sensor, vendor

    # If the whole raw text looks like a clean PN (must contain at least one digit)
    if re.match(r"^(?=.*\d)[A-Z0-9][A-Z0-9\-_]{2,30}$", raw, re.IGNORECASE):
        vendor = guess_sensor_vendor(raw)
        return raw.upper(), vendor

    return None, None


# ---------------------------------------------------------------------------
# Strategy 2: cross-reference against sensor_library.json
# ---------------------------------------------------------------------------
def cross_reference(
    cam: dict[str, Any],
    sensor_lib: list[dict[str, Any]],
    *,
    pixel_tol: float = 0.5,
) -> tuple[str | None, str | None, float]:
    """Match a camera without sensor against the known sensor library.

    Matches by: res_w == res_w AND pixel_um within ±pixel_tol.

    Only returns a match if at least one existing camera in the library uses
    the same sensor (``camera_count >= 1``), to increase confidence.

    Returns (sensor, chip_vendor, confidence) or (None, None, 0.0).
    """
    res_w = cam.get("res_w")
    res_h = cam.get("res_h")
    pixel_um = cam.get("pixel_um")

    if not res_w or not res_h or pixel_um is None:
        return None, None, 0.0

    candidates: list[tuple[dict[str, Any], float]] = []
    for entry in sensor_lib:
        if entry.get("res_w") != res_w or entry.get("res_h") != res_h:
            continue
        lib_pixel = entry.get("pixel_um")
        if lib_pixel is None:
            continue
        diff = abs(pixel_um - lib_pixel)
        if diff <= pixel_tol:
            candidates.append((entry, diff))

    if not candidates:
        return None, None, 0.0

    # Prefer entries with camera_count > 0
    confirmed = [(e, d) for e, d in candidates if e.get("camera_count", 0) > 0]
    if confirmed:
        confirmed.sort(key=lambda x: (x[1], -x[0].get("camera_count", 0)))
        best = confirmed[0][0]
        confidence = 0.85 if confirmed[0][1] < 0.1 else 0.7
        return best["sensor"], guess_sensor_vendor(best["sensor"]), confidence

    # Fallback: use any match from xlsx, lower confidence
    candidates.sort(key=lambda x: x[1])
    best = candidates[0][0]
    return best["sensor"], guess_sensor_vendor(best["sensor"]), 0.5


# ---------------------------------------------------------------------------
# Strategy 3: manual curated mapping
# ---------------------------------------------------------------------------
def load_curated_map() -> dict[str, dict[str, dict[str, Any]]]:
    """Load manual sensor mappings from ``curated_sensors.json``.

    Returns dict of ``{brand_slug: {model: {sensor, chip_vendor, remark}}}``.
    """
    if not CURATED_PATH.exists():
        return {}
    try:
        return json.loads(CURATED_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def apply_curated(
    cam: dict[str, Any],
    brand_slug: str,
    curated_map: dict[str, dict[str, dict[str, Any]]],
) -> tuple[str | None, str | None]:
    """Check curated mapping for this camera model."""
    brand_map = curated_map.get(brand_slug, {})
    model = cam.get("model", "")
    entry = brand_map.get(model)
    if entry is None:
        return None, None
    sensor = entry.get("sensor")
    vendor = entry.get("chip_vendor") or guess_sensor_vendor(sensor)
    return sensor, vendor


# ---------------------------------------------------------------------------
# Main enrichment entry point
# ---------------------------------------------------------------------------
def enrich_camera(
    cam: dict[str, Any],
    brand_slug: str,
    sensor_lib: list[dict[str, Any]],
    curated_map: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Try to fill ``sensor`` and ``chip_vendor_guess`` for a single camera.

    Returns the modified camera dict (adds ``_sensor_source`` for auditing).
    If sensor is already present, returns unchanged.
    """
    if cam.get("sensor"):
        return cam

    if curated_map is None:
        curated_map = load_curated_map()

    # Strategy 3 first (curated is authoritative)
    sensor, vendor = apply_curated(cam, brand_slug, curated_map)
    if sensor:
        cam["sensor"] = sensor
        cam["chip_vendor_guess"] = vendor
        cam["_sensor_source"] = "curated"
        return cam

    # Strategy 1: parse from sensor_raw
    sensor, vendor = parse_sensor_from_raw(cam.get("sensor_raw"))
    if sensor:
        cam["sensor"] = sensor
        cam["chip_vendor_guess"] = vendor
        cam["_sensor_source"] = "parsed_from_raw"
        return cam

    # Strategy 2: cross-reference
    sensor, vendor, confidence = cross_reference(cam, sensor_lib)
    if sensor and confidence >= 0.5:
        cam["sensor"] = sensor
        cam["chip_vendor_guess"] = vendor
        cam["_sensor_source"] = f"cross_ref({confidence:.0%})"
        return cam

    return cam


# ---------------------------------------------------------------------------
# Batch operations
# ---------------------------------------------------------------------------
def load_sensor_lib() -> list[dict[str, Any]]:
    if SENSOR_LIB_PATH.exists():
        data = json.loads(SENSOR_LIB_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    return []


def enrich_file(
    json_path: Path,
    brand_slug: str,
    sensor_lib: list[dict[str, Any]],
    curated_map: dict[str, dict[str, dict[str, Any]]],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Enrich all cameras in a single brand JSON file.

    Returns report dict.
    """
    if not json_path.exists():
        return {"file": str(json_path), "ok": False, "error": "not_found"}

    cameras = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(cameras, list):
        return {"file": str(json_path), "ok": False, "error": "not_a_list"}

    total = len(cameras)
    filled = 0
    already = sum(1 for c in cameras if c.get("sensor"))
    sources: Counter[str] = Counter()

    for cam in cameras:
        before = cam.get("sensor")
        enrich_camera(cam, brand_slug, sensor_lib, curated_map)
        if cam.get("sensor") and not before:
            filled += 1
            src = cam.get("_sensor_source", "unknown")
            sources[src] += 1

    if not dry_run and filled > 0:
        json_path.write_text(
            json.dumps(cameras, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "file": str(json_path),
        "ok": True,
        "total": total,
        "already_had": already,
        "filled": filled,
        "remaining": total - already - filled,
        "sources": dict(sources),
    }


def discover_brand_files() -> list[tuple[str, Path]]:
    """Yield (brand_slug, path) for all clean camera JSON files."""
    pairs: list[tuple[str, Path]] = []
    for p in sorted(CLEAN.glob("*_cameras.json")):
        if "ALL_" in p.name or "sensor_" in p.name:
            continue
        brand = p.name.replace("_linescan_cameras.json", "").replace("_cameras.json", "")
        pairs.append((brand, p))
    return pairs


def enrich_all(*, dry_run: bool = False) -> dict[str, Any]:
    """Enrich all brand camera files found in the clean directory."""
    sensor_lib = load_sensor_lib()
    curated_map = load_curated_map()
    print(f"[enrich] sensor_library: {len(sensor_lib)} entries, curated brands: {list(curated_map)}")

    files = discover_brand_files()
    grand_total = 0
    grand_filled = 0
    grand_already = 0
    reports: list[dict[str, Any]] = []

    for brand, path in files:
        report = enrich_file(path, brand, sensor_lib, curated_map, dry_run=dry_run)
        reports.append(report)
        if report["ok"]:
            grand_total += report["total"]
            grand_already += report["already_had"]
            grand_filled += report["filled"]
            if report["filled"]:
                print(
                    f"  [{brand}] {report['filled']}/{report['total']} filled "
                    f"(had {report['already_had']}, sources={report.get('sources',{})})"
                )

    print(
        f"\n[enrich] DONE: {grand_filled} filled / {grand_total} total "
        f"({grand_already} already had sensor) → "
        f"{grand_already + grand_filled}/{grand_total} "
        f"({(grand_already + grand_filled) / max(grand_total, 1) * 100:.1f}%)"
    )
    return {
        "grand_total": grand_total,
        "grand_filled": grand_filled,
        "grand_already": grand_already,
        "reports": reports,
    }


def gap_report() -> dict[str, Any]:
    """Print a sensor-coverage gap report without modifying anything."""
    files = discover_brand_files()
    out: dict[str, dict] = {}
    for brand, path in files:
        cameras = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cameras, list):
            continue
        total = len(cameras)
        has_sensor = sum(1 for c in cameras if c.get("sensor"))
        has_raw = sum(1 for c in cameras if c.get("sensor_raw"))
        if has_sensor < total:
            out[brand] = {
                "total": total,
                "has_sensor": has_sensor,
                "has_raw": has_raw,
                "missing": total - has_sensor,
                "coverage_pct": round(has_sensor / max(total, 1) * 100, 1),
            }
    print(f"{'Brand':20s} | {'Total':>5} | {'Has sensor':>10} | {'Coverage':>8} | {'Has raw':>7}")
    print("-" * 60)
    for brand in sorted(out):
        r = out[brand]
        print(
            f"{brand:20s} | {r['total']:5d} | {r['has_sensor']:10d} | "
            f"{r['coverage_pct']:7.1f}% | {r['has_raw']:7d}"
        )
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="Centralized sensor enrichment")
    ap.add_argument("--brand", help="Enrich a single brand slug")
    ap.add_argument("--dry-run", action="store_true", help="Don't write files")
    ap.add_argument("--report-only", action="store_true", help="Just print gap report, no enrichment")
    args = ap.parse_args()

    if args.report_only:
        gap_report()
        return

    sensor_lib = load_sensor_lib()
    curated_map = load_curated_map()
    print(f"[enrich] sensor_library: {len(sensor_lib)} sensors, "
          f"curated brands: {list(curated_map)}")

    if args.brand:
        brand = args.brand
        path = CLEAN / f"{brand}_cameras.json"
        if not path.exists():
            path = CLEAN / f"{brand}_linescan_cameras.json"
        if not path.exists():
            print(f"[enrich] brand '{brand}' not found in clean/")
            return
        report = enrich_file(path, brand, sensor_lib, curated_map, dry_run=args.dry_run)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        enrich_all(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
