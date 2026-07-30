"""
Build unified master camera catalog after brand scrapes.

Merges:
  - *_cameras.json          (area / highspeed / scientific, etc.)
  - *_linescan_cameras.json (line-scan / TDI)

Writes class_primary / class_secondary for selector UI navigation.

Usage:
  python -m scrapers.lib.build_master_catalog
  python -m scrapers.lib.build_master_catalog --no-xlsx
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

CLEAN = Path(__file__).resolve().parents[1] / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

from scrapers.lib.normalize import (  # noqa: E402
    estimate_pixel_from_optical,
    normalize_brand_display,
    normalize_color,
    refine_color_with_sensor,
    normalize_interface,
    normalize_lens_mount,
    normalize_optical_format,
    normalize_shutter,
    optical_format_from_res,
    sanitize_pixel_um,
    sensor_size_mm,
)

# brand_slug → primary class (area files only; linescan files force linescan)
BRAND_PRIMARY: dict[str, str] = {
    # highspeed
    "sszn": "highspeed",
    "revealer": "highspeed",
    "photron": "highspeed",
    "phantom": "highspeed",
    "aos": "highspeed",
    "mikrotron": "highspeed",
    "optronis": "highspeed",
    "ixcameras": "highspeed",
    "nac": "highspeed",
    "idt": "highspeed",
    # scientific
    "andor": "scientific",
    "pco": "scientific",
    "photometrics": "scientific",
    "princeton": "scientific",
    "raptor": "scientific",
    "tucsen": "scientific",
    # microscopy
    "touptek": "microscopy",
    "catchbest": "microscopy",
    # linescan-only brands (also handled by filename)
    "ned": "linescan",
    "brigates": "linescan",
    "chromasens": "linescan",
    "e2v": "linescan",
    "hamamatsu": "linescan",
    "gpixel": "sensor",
}

# brand_slug → secondary tags (comma-free list)
BRAND_SECONDARY: dict[str, list[str]] = {
    "sszn": ["scientific_subset"],
    "revealer": ["scientific_subset"],
    "pco": ["highspeed_subset"],
    "tucsen": ["microscopy_subset"],
    "touptek": ["scientific_subset"],
    "catchbest": ["area_mv"],
    "artray": ["special_waveband"],
    "xenics": ["special_waveband"],
    "nip": ["special_waveband"],
    "bluevision": ["special_waveband"],
    "adimec": ["special_waveband"],
    "jai": ["special_waveband"],
    "lucid": ["special_waveband"],
    "omron": ["special_waveband"],
    "opt": ["special_waveband"],
    "basler": ["special_waveband"],
    "crevis": ["special_waveband"],
    "daheng": ["special_waveband"],
    "avt": ["highspeed_subset"],
    "ximea": ["highspeed_subset"],
    "raptor": ["special_waveband"],
    "princeton": ["special_waveband"],
    "hamamatsu": ["scientific"],
}

CLASS_ZH = {
    "area_mv": "面阵工业相机",
    "linescan": "线阵/TDI相机",
    "highspeed": "高速相机",
    "scientific": "科学相机",
    "microscopy": "显微/制冷相机",
    "sensor": "传感器(非整机)",
}


def load_list(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[skip] {path.name}: {e}", flush=True)
        return []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for k in ("items", "cameras", "data", "products"):
            if isinstance(data.get(k), list):
                return [x for x in data[k] if isinstance(x, dict)]
    return []


def infer_scan_type(row: dict[str, Any], is_linescan_file: bool) -> str:
    if is_linescan_file:
        st = (row.get("scan_type") or "").lower()
        if "tdi" in st:
            return "TDI"
        return "line-scan"
    st = (row.get("scan_type") or "").lower()
    if st in {"line-scan", "line", "linescan", "tdi"}:
        return "TDI" if "tdi" in st else "line-scan"
    # height ≈ 1
    try:
        if row.get("res_h") is not None and int(row["res_h"]) <= 2:
            if row.get("line_rate_khz") or row.get("res_w", 0) and int(row.get("res_w") or 0) >= 1024:
                return "line-scan"
    except (TypeError, ValueError):
        pass
    return "area-scan"


def infer_waveband(row: dict[str, Any]) -> str | None:
    blob = " ".join(
        str(row.get(k) or "")
        for k in ("color", "color_zh", "category", "wavelength", "series", "remark", "model")
    ).upper()
    if "SWIR" in blob or "INGAAS" in blob or "TNIR" in blob:
        return "SWIR"
    if "MWIR" in blob:
        return "MWIR"
    if "LWIR" in blob or "THERMO" in blob:
        return "LWIR"
    if re.search(r"\bUV\b|ULTRAVIOLET", blob) and "UVC" not in blob:
        return "UV"
    if "NIR" in blob and "SWIR" not in blob:
        return "NIR"
    if "POLAR" in blob or "偏振" in blob:
        return "Polarization"
    return None


def classify(brand_key: str, row: dict[str, Any], is_linescan_file: bool) -> tuple[str, list[str]]:
    secs = list(BRAND_SECONDARY.get(brand_key, []))
    scan = infer_scan_type(row, is_linescan_file)
    wb = infer_waveband(row)
    if wb and "special_waveband" not in secs:
        secs.append("special_waveband")

    if is_linescan_file or scan in {"line-scan", "TDI"}:
        primary = "linescan"
        if brand_key in {"hamamatsu", "tucsen", "princeton"} and "scientific" not in secs:
            secs.append("scientific")
        return primary, secs

    # row-level overrides for mixed brands
    cat = str(row.get("category") or "").lower()
    fam = str(row.get("family") or "").lower()
    blob = f"{cat} {fam} {row.get('series') or ''}".lower()

    if brand_key == "pco" and ("dimax" in blob or "high-speed" in cat or "highspeed" in cat):
        return "highspeed", secs
    if brand_key in {"sszn", "revealer"} and ("scmos" in blob or "科学" in blob or "solis" in blob or "gloria" in blob):
        return "scientific", secs
    if brand_key == "tucsen" and ("microscopy" in blob or "michrome" in blob or "truechrome" in blob):
        return "microscopy", secs

    primary = BRAND_PRIMARY.get(brand_key, "area_mv")
    return primary, secs


# linescan "4k" / "16k" shorthand → horizontal pixels
_LINESCAN_K_RES: dict[str, int] = {
    "1k": 1024,
    "2k": 2048,
    "3k": 3072,
    "4k": 4096,
    "6k": 6144,
    "8k": 8192,
    "9k": 9216,
    "12k": 12288,
    "16k": 16384,
    "18k": 18432,
    "23k": 23552,
}


def _parse_res_from_text(res: str) -> tuple[int | None, int | None]:
    """Parse resolution text into (w, h). Supports area and linescan forms."""
    if not res:
        return None, None
    s = str(res).replace(",", "").strip()
    # 8208(H)x256(V) / 8208(H)×256(V)
    m = re.search(
        r"(\d+)\s*(?:\(H\))?\s*[x×*]\s*\(?\s*(\d+)(?:\s*\+\s*(\d+))?\)?\s*(?:\(V\))?",
        s,
        re.I,
    )
    if m:
        w = int(m.group(1))
        h = int(m.group(2))
        if m.group(3):
            h += int(m.group(3))
        return w, h
    # plain 1920x1080
    m = re.search(r"(\d+)\s*[x×*]\s*(\d+)", s, re.I)
    if m:
        return int(m.group(1)), int(m.group(2))
    # linescan "4k" / "16K"
    m = re.fullmatch(r"(\d+)\s*[kK]", s)
    if m:
        key = f"{int(m.group(1))}k"
        if key in _LINESCAN_K_RES:
            return _LINESCAN_K_RES[key], 1
    if s.lower() in _LINESCAN_K_RES:
        return _LINESCAN_K_RES[s.lower()], 1
    # "4096 pixels" / "4096x1" already covered; "16384 pixels"
    m = re.fullmatch(r"(\d+)\s*pixels?", s, re.I)
    if m:
        return int(m.group(1)), 1
    return None, None


def normalize_row(
    row: dict[str, Any],
    *,
    brand_key: str,
    is_linescan_file: bool,
    source_file: str,
) -> dict[str, Any]:
    primary, secs = classify(brand_key, row, is_linescan_file)
    scan = infer_scan_type(row, is_linescan_file)
    is_ls = is_linescan_file or scan in {"line-scan", "TDI"}
    model = row.get("model") or row.get("product_name") or ""
    res_w = row.get("res_w")
    res_h = row.get("res_h")
    res = row.get("res_text") or ""

    # fill res_w/h from text when scrapers only left "1920x1080" / "2MP" / "4k"
    if (not res_w or not res_h) and res:
        pw, ph = _parse_res_from_text(str(res))
        if not res_w and pw:
            res_w = pw
        if not res_h and ph:
            res_h = ph
    # 1080p name + ~2MP → 1920×1080 (e.g. OCAM1080P2MPB)
    if (not res_w or not res_h) and re.search(r"1080", f"{model} {res}", re.I):
        try:
            mp_v = float(row.get("mp")) if row.get("mp") is not None else None
        except (TypeError, ValueError):
            mp_v = None
        if mp_v is not None and 1.8 <= mp_v <= 2.3:
            res_w, res_h = 1920, 1080
        elif re.search(r"1080p|1080P", f"{model} {res}"):
            res_w, res_h = 1920, 1080

    # linescan: missing vertical lines → default 1 (sensor length = res_w × pixel)
    # multi-line / TDI keep explicit res_h when present (2, 3, 4, 256, …)
    if is_ls and res_w and (not res_h or res_h == 0):
        res_h = 1

    if not res and res_w and res_h:
        res = f"{res_w}x{res_h}"
    elif not res and res_w and is_ls:
        res = f"{res_w}x{res_h or 1}"
    elif res_w and res_h and (not res or re.fullmatch(r"[\d.]+MP", str(res), re.I)):
        res = f"{res_w}x{res_h}"

    brand = normalize_brand_display(row.get("brand") or brand_key, brand_key) or brand_key
    px, px_flag = sanitize_pixel_um(row.get("pixel_um"))
    sh = normalize_shutter(row.get("shutter"))
    col = refine_color_with_sensor(
        row.get("color") or row.get("color_zh"),
        sensor=row.get("sensor"),
        model=row.get("model"),
    )
    raw_iface = row.get("interface")
    iface = normalize_interface(raw_iface)
    if iface is None:
        # do not fall back to raw for lens-mount misfiles or non-protocol labels
        from scrapers.lib.normalize import (
            is_lens_mount_misfiled_as_interface,
            is_non_protocol_interface,
        )

        if is_lens_mount_misfiled_as_interface(raw_iface):
            iface = ""
            # rescue into mount if missing
            if not (row.get("lens_mount") or "").strip():
                rescued = normalize_lens_mount(str(raw_iface or ""))
                if rescued:
                    row = dict(row)
                    row["lens_mount"] = rescued
        elif is_non_protocol_interface(raw_iface):
            iface = ""
        else:
            iface = (raw_iface or "") if raw_iface is not None else ""
    mount = normalize_lens_mount(row.get("lens_mount")) or ""

    # optical format: normalize catalog, but prefer res×pixel calc (same chip → same format)
    optic_catalog = normalize_optical_format(row.get("optical_format"))
    # fill missing pixel from type + resolution (e.g. AFDM101 has 1/2.8" + 1920×1080, no pixel)
    if px is None and optic_catalog:
        est = estimate_pixel_from_optical(res_w, res_h, optic_catalog)
        if est is not None:
            px = est
            if not px_flag:
                px_flag = "pixel_um_from_optical"

    optic_calc, diag_mm = optical_format_from_res(res_w, res_h, px)
    # Prefer curated/catalog type labels (e.g. official 1.4") over nearest-standard
    # guess from diagonal (which may map 1.4" sensors to 4/3"). Use calc when catalog empty
    # or only has approx mm form (~22.7mm).
    if optic_catalog and not str(optic_catalog).startswith("~"):
        optic_label = optic_catalog
    else:
        optic_label = optic_calc or optic_catalog or ""

    size_w, size_h = sensor_size_mm(res_w, res_h, px)

    out = {
        "brand_key": brand_key,
        "brand": brand,
        "model": model,
        "series": row.get("series") or "",
        "class_primary": primary,
        "class_primary_zh": CLASS_ZH.get(primary, primary),
        "class_secondary": ",".join(secs) if secs else "",
        "scan_type": scan,
        "category": row.get("category") or "",
        "sensor": row.get("sensor") or "",
        "res_w": res_w,
        "res_h": res_h,
        "res": res or "",
        "mp": row.get("mp"),
        "fps": row.get("fps"),
        "line_rate_khz": row.get("line_rate_khz"),
        "interface": iface,
        "lens_mount": mount,
        "optical_format": optic_label or "",
        "sensor_diag_mm": diag_mm,
        "sensor_size_w_mm": size_w,
        "sensor_size_h_mm": size_h,
        "color": col or "",
        "wavelength": row.get("wavelength") or "",
        "pixel_um": px,
        "shutter": sh or "",
        "url": row.get("url") or "",
        "source_file": source_file,
        "scraped_at": row.get("scraped_at") or "",
        "status": row.get("status") or "",
    }
    if px_flag:
        out["data_flag_pixel_um"] = px_flag
    # peer / sibling estimates — keep for export/trace; UI must use fps only
    if row.get("fps_est") is not None:
        out["fps_est"] = row.get("fps_est")
    if row.get("fps_est_method"):
        out["fps_est_method"] = row.get("fps_est_method")
    if row.get("fps_est_source"):
        out["fps_est_source"] = row.get("fps_est_source")
    if row.get("fps_est_peers_n") is not None:
        out["fps_est_peers_n"] = row.get("fps_est_peers_n")
    if row.get("data_flag_fps"):
        out["data_flag_fps"] = row.get("data_flag_fps")
    # keep real fps and fps_est separate; UI may show either, without source labels
    if out.get("data_flag_fps") in {
        "estimated_peer_not_measured",
        "estimated_sibling_not_measured",
        "estimated",
        "peer_estimate",
    }:
        # do not overwrite empty fps with est in master fps column
        out["fps"] = None
    return out


def collect() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []

    area_files = sorted(
        p for p in CLEAN.glob("*_cameras.json") if "linescan" not in p.name
    )
    linescan_files = sorted(CLEAN.glob("*_linescan_cameras.json"))

    for f in area_files:
        brand_key = f.name.replace("_cameras.json", "")
        data = load_list(f)
        for r in data:
            rows.append(
                normalize_row(r, brand_key=brand_key, is_linescan_file=False, source_file=f.name)
            )
        inventory.append(
            {
                "brand_key": brand_key,
                "kind": "area",
                "file": f.name,
                "count": len(data),
            }
        )

    for f in linescan_files:
        brand_key = f.name.replace("_linescan_cameras.json", "")
        data = load_list(f)
        for r in data:
            rows.append(
                normalize_row(r, brand_key=brand_key, is_linescan_file=True, source_file=f.name)
            )
        inventory.append(
            {
                "brand_key": brand_key,
                "kind": "linescan",
                "file": f.name,
                "count": len(data),
            }
        )

    rows.sort(
        key=lambda r: (
            r.get("class_primary") or "",
            str(r.get("brand") or ""),
            str(r.get("model") or ""),
        )
    )
    inventory.sort(key=lambda x: (-x["count"], x["brand_key"], x["kind"]))
    return rows, inventory


def _col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell_xml(ref: str, value: Any) -> str:
    if value is None or value == "":
        return f'<c r="{ref}"/>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'


def write_xlsx_stdlib(
    path: Path,
    rows: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    class_counts: list[tuple[str, int]],
) -> None:
    cols = [
        ("class_primary_zh", "大类"),
        ("brand", "品牌"),
        ("model", "型号"),
        ("series", "系列"),
        ("scan_type", "扫描类型"),
        ("sensor", "传感器"),
        ("res", "分辨率"),
        ("mp", "MP"),
        ("fps", "帧率"),
        ("line_rate_khz", "行频kHz"),
        ("interface", "接口"),
        ("color", "颜色"),
        ("pixel_um", "像元um"),
        ("url", "产品页"),
        ("brand_key", "内部key"),
        ("class_secondary", "次级标签"),
        ("source_file", "源文件"),
    ]
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        "<sheetData>",
    ]
    cells = [_cell_xml(f"{_col_letter(i)}1", lab) for i, (_, lab) in enumerate(cols, 1)]
    parts.append(f'<row r="1">{"".join(cells)}</row>')
    # Cap xlsx body if huge — full data still in JSON/CSV
    max_xlsx = 50000
    for ri, row in enumerate(rows[:max_xlsx], 2):
        cells = [
            _cell_xml(f"{_col_letter(i)}{ri}", row.get(k)) for i, (k, _) in enumerate(cols, 1)
        ]
        parts.append(f'<row r="{ri}">{"".join(cells)}</row>')
    parts.append("</sheetData></worksheet>")
    sheet1 = "".join(parts)

    # brand inventory
    inv_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>',
        f'<row r="1">{_cell_xml("A1", "品牌")}{_cell_xml("B1", "类型")}{_cell_xml("C1", "机型数")}{_cell_xml("D1", "文件")}</row>',
    ]
    for i, inv in enumerate(inventory, 2):
        inv_parts.append(
            f'<row r="{i}">'
            f'{_cell_xml(f"A{i}", inv["brand_key"])}'
            f'{_cell_xml(f"B{i}", inv["kind"])}'
            f'{_cell_xml(f"C{i}", inv["count"])}'
            f'{_cell_xml(f"D{i}", inv["file"])}'
            f"</row>"
        )
    inv_parts.append("</sheetData></worksheet>")
    sheet2 = "".join(inv_parts)

    # class summary
    sum_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>',
        f'<row r="1">{_cell_xml("A1", "大类")}{_cell_xml("B1", "机型数")}</row>',
    ]
    for i, (k, v) in enumerate(class_counts, 2):
        sum_parts.append(
            f'<row r="{i}">{_cell_xml(f"A{i}", CLASS_ZH.get(k, k))}{_cell_xml(f"B{i}", v)}</row>'
        )
    sum_parts.append(
        f'<row r="{len(class_counts)+3}">{_cell_xml(f"A{len(class_counts)+3}", "合计")}{_cell_xml(f"B{len(class_counts)+3}", sum(c for _, c in class_counts))}</row>'
    )
    sum_parts.append(
        f'<row r="{len(class_counts)+5}">{_cell_xml(f"A{len(class_counts)+5}", f"生成日期: {date.today().isoformat()}")}</row>'
    )
    sum_parts.append("</sheetData></worksheet>")
    sheet3 = "".join(sum_parts)

    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet3.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    wb = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="全部相机" sheetId="1" r:id="rId1"/>
    <sheet name="品牌清单" sheetId="2" r:id="rId2"/>
    <sheet name="大类汇总" sheetId="3" r:id="rId3"/>
  </sheets>
</workbook>"""
    wb_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet3.xml"/>
</Relationships>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet1)
        z.writestr("xl/worksheets/sheet2.xml", sheet2)
        z.writestr("xl/worksheets/sheet3.xml", sheet3)
    print(f"[out] {path}", flush=True)


def write_outputs(
    rows: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    *,
    write_xlsx: bool = True,
) -> None:
    CLEAN.mkdir(parents=True, exist_ok=True)
    class_counts = Counter(r.get("class_primary") for r in rows)
    class_list = class_counts.most_common()

    jpath = CLEAN / "ALL_cameras_list.json"
    cpath = CLEAN / "ALL_cameras_list.csv"
    inv_path = CLEAN / "brand_inventory.json"
    meta_path = CLEAN / "master_catalog_meta.json"

    jpath.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = list(rows[0].keys()) if rows else []
    with cpath.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    inv_path.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {
        "generated_at": date.today().isoformat(),
        "total_models": len(rows),
        "area_files": sum(1 for i in inventory if i["kind"] == "area"),
        "linescan_files": sum(1 for i in inventory if i["kind"] == "linescan"),
        "unique_brand_keys": len({i["brand_key"] for i in inventory}),
        "class_counts": {k: v for k, v in class_list},
        "class_zh": {k: CLASS_ZH.get(k, k) for k, _ in class_list},
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[out] {jpath} ({len(rows)})", flush=True)
    print(f"[out] {cpath}", flush=True)
    print(f"[out] {inv_path}", flush=True)
    print(f"[out] {meta_path}", flush=True)
    print("=== CLASS SUMMARY ===", flush=True)
    for k, v in class_list:
        print(f"  {CLASS_ZH.get(k, k):12s}  {v:6d}", flush=True)
    print(f"  合计            {len(rows):6d}", flush=True)
    print("=== TOP BRANDS (files) ===", flush=True)
    for inv in inventory[:20]:
        print(f"  {inv['count']:5d}  {inv['brand_key']:16s}  {inv['kind']}", flush=True)

    if write_xlsx:
        x1 = CLEAN / "ALL_cameras_list.xlsx"
        x2 = DESKTOP / "全部相机选型总表.xlsx"
        write_xlsx_stdlib(x1, rows, inventory, class_list)
        try:
            write_xlsx_stdlib(x2, rows, inventory, class_list)
        except OSError as e:
            alt = DESKTOP / "全部相机选型总表_新.xlsx"
            write_xlsx_stdlib(alt, rows, inventory, class_list)
            print(f"[warn] desktop: {e} → {alt}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build master camera catalog")
    ap.add_argument("--no-xlsx", action="store_true")
    args = ap.parse_args()
    rows, inventory = collect()
    write_outputs(rows, inventory, write_xlsx=not args.no_xlsx)


if __name__ == "__main__":
    main()
