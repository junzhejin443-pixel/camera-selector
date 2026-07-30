"""
SVS-Vistek industrial area-scan adapter.

SVS-Vistek is now part of Allied Vision; legacy svs-vistek.com redirects.
Phase 1 uses offline 面阵对比分析表0531.xlsx (brand=SVS) which has complete
model / sensor / res / fps / interface rows.

Optional: attach product page URLs on alliedvision.com when pattern-matchable.

Usage:
  python -m scrapers.brands.svs.adapter
  python -m scrapers.brands.svs.adapter --xlsx "C:\\path\\to\\面阵对比分析表0531.xlsx"
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.import_sensor_xlsx import fix_optical_format  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

DEFAULT_XLSX = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "svs"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")
AV_AREA = "https://www.alliedvision.com/en/products/area-scan-cameras"


def series_from_model(model: str) -> str:
    m = (model or "").strip()
    ml = m.lower()
    for pref in ("shr", "fxo", "exo", "hrc", "hr", "eco", "evo"):
        if ml.startswith(pref):
            return pref.upper() if pref != "hrc" else "HR"
    # e.g. HR with capital
    mm = re.match(r"([A-Za-z]+)", m)
    return (mm.group(1) if mm else "SVS").upper()


def map_interface(raw: Any, model: str | None = None) -> str | None:
    blob = f"{raw or ''} {model or ''}".upper().replace(" ", "")
    # model suffix hints: XGE=10GigE, U3=USB3, CL=CameraLink, CX=CXP, GE=GigE
    if "100G" in blob or "100GIGE" in blob:
        return "100GigE"
    if "50G" in blob or "50GIGE" in blob:
        return "50GigE"
    if "25G" in blob or "25GIGE" in blob:
        return "25GigE"
    if re.search(r"(?<![0-9])10G(?![0-9])|10GIGE|XGE", blob):
        return "10GigE"
    if "5GIGE" in blob or re.search(r"(?<![0-9.])5G(?![0-9])", blob):
        return "5GigE"
    if "CXP" in blob or "COAX" in blob or re.search(r"CX(?![A-Z0-9]*GE)", blob):
        # model shr461CCX ends with CX
        if "CXP" in blob or "COAX" in blob or blob.endswith("CX") or "CCX" in blob or "MCX" in blob:
            return "CXP"
    if "CL" in blob or "CAMERALINK" in blob or "CAMERALINK" in blob:
        # MCL / CCL suffixes
        if re.search(r"(CL|MCL|CCL)$", (model or "").upper()) or "CL" == str(raw or "").upper().strip():
            return "CL"
        if "CL" in str(raw or "").upper():
            return "CL"
    if "U3" in blob or "USB3" in blob or "USB3.0" in blob:
        return "USB3"
    if "U2" in blob or "USB2" in blob:
        return "USB2"
    if "GIGE" in blob or re.search(r"(?<![0-9A-Z])GE$", blob) or str(raw or "").upper().strip() in {
        "GE",
        "GIGE",
        "千兆",
    }:
        return "GigE"
    # model patterns
    mu = (model or "").upper()
    if re.search(r"XGE$", mu) or "10G" in mu:
        return "10GigE"
    if re.search(r"U3$", mu):
        return "USB3"
    if re.search(r"(MCL|CCL|CL)$", mu):
        return "CL"
    if re.search(r"(MCX|CCX|CX)$", mu):
        return "CXP"
    if re.search(r"(MGE|CGE|GE)$", mu):
        return "GigE"
    raw_s = str(raw).strip() if raw is not None else ""
    return raw_s or None


def map_color(raw: Any, model: str | None = None) -> tuple[str | None, str | None]:
    m = (model or "").upper()
    # SVS pattern: ...M... mono, ...C... color before interface suffix
    # hr387MXGE, hr387CXGE, exo814MU3, exo814CU3, shr461CCX
    if re.search(r"[0-9]C[A-Z]", m) or re.search(r"C(U3|GE|XGE|CL|CX|CXP)$", m):
        return "Color", "彩色"
    if re.search(r"[0-9]M[A-Z]", m) or re.search(r"M(U3|GE|XGE|CL|CX|CXP)$", m):
        return "Mono", "黑白"
    if raw is not None:
        s = str(raw).strip()
        if "黑白" in s or s.upper() in {"M", "MONO", "B/W", "BW"}:
            return "Mono", "黑白"
        if "彩色" in s or s.upper() in {"C", "COLOR", "COLOUR"}:
            return "Color", "彩色"
        if "偏振" in s or "POLAR" in s.upper():
            return "Polarization", "偏振"
        if "NIR" in s.upper():
            return "NIR", "NIR"
        if "SWIR" in s.upper():
            return "SWIR", "SWIR"
        n = normalize_color(s)
        if n == "Mono":
            return "Mono", "黑白"
        if n == "Color":
            return "Color", "彩色"
    return None, None


def map_shutter(raw: Any) -> str | None:
    if raw is None or str(raw).strip() == "":
        return None
    s = str(raw).strip().upper()
    if s in {"G", "GS", "GLOBAL"}:
        return "Global"
    if s in {"R", "RS", "ROLLING"}:
        return "Rolling"
    return normalize_shutter(str(raw))


def parse_optical_cell(raw: Any) -> str | None:
    if raw is None or str(raw).strip() == "":
        return None
    # excel may store 1.1 as float, 2/3 as 0.666
    if isinstance(raw, (int, float)):
        f = float(raw)
        if abs(f - 2 / 3) < 0.02:
            return '2/3"'
        if abs(f - 1 / 2) < 0.02:
            return '1/2"'
        if abs(f - 1 / 1.8) < 0.02 or abs(f - 0.556) < 0.02:
            return '1/1.8"'
        if abs(f - 1.1) < 0.05:
            return '1.1"'
        if abs(f - 1.0) < 0.02:
            return '1"'
        if abs(f - 4 / 3) < 0.05:
            return '4/3"'
        # 35mm style large format as number?
        if f >= 10:
            return f"{f:g}mm"
        return fix_optical_format(str(raw))
    s = str(raw).strip()
    if re.search(r"mm", s, re.I):
        return s
    return fix_optical_format(s)


def guess_url(model: str, series: str) -> str | None:
    """Best-effort product family URL on Allied Vision (not leaf SKU)."""
    s = series.lower()
    if s in {"exo", "fxo", "hr", "shr"}:
        return f"{AV_AREA}/{s}"
    return AV_AREA


def load_offline(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"offline xlsx not found: {path}")
    wb = load_workbook(path, data_only=True)
    ws = wb["总表"] if "总表" in wb.sheetnames else wb.active
    hdr = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    idx = {str(h).strip(): i for i, h in enumerate(hdr) if h}

    def cell(row: tuple, key: str) -> Any:
        i = idx.get(key)
        return row[i] if i is not None and i < len(row) else None

    out: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for row in ws.iter_rows(min_row=2, values_only=True):
        brand = cell(row, "品牌")
        if not brand or str(brand).strip().upper() not in {"SVS", "SVS-VISTEK", "SVSVISTEK"}:
            continue
        model = str(cell(row, "型号") or "").strip()
        if not model:
            continue
        res_raw = cell(row, "分辨率")
        res_w = res_h = res_text = None
        if res_raw is not None:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x")
            )
        sensor = cell(row, "传感器")
        sensor_s = str(sensor).strip() if sensor not in (None, "") else None
        if sensor_s:
            sensor_s = re.sub(r"\s+", "", sensor_s)
            # PYTHON-25K style keep hyphen
            sensor_s = sensor_s.replace("PYTHON", "PYTHON") if "PYTHON" in sensor_s.upper() else sensor_s

        color, color_zh = map_color(cell(row, "颜色"), model)
        optical = parse_optical_cell(cell(row, "光学接口"))
        shutter = map_shutter(cell(row, "曝光模式"))
        fps = parse_fps(cell(row, "帧率"))
        mp = parse_mp(cell(row, "像素数"))
        if mp is None and res_w and res_h:
            mp = round(res_w * res_h / 1e6, 2)
        pixel = parse_pixel_um(cell(row, "像元大小"))
        iface = map_interface(cell(row, "接口"), model)
        series = series_from_model(model)

        disc = cell(row, "是否停产")
        promo = cell(row, "是否促销")
        remarks = []
        if disc not in (None, "", 0, "0", "否", "N", "n"):
            remarks.append(f"停产标记={disc}")
        if promo not in (None, "", 0, "0", "否", "N", "n"):
            remarks.append(f"促销标记={promo}")
        # extra columns sometimes have tap info
        # not in standard header

        out.append(
            {
                "model": model,
                "brand": "SVS-Vistek",
                "series": series,
                "category": series,
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": guess_sensor_vendor(sensor_s),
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
                "url": guess_url(model, series),
                "status": "offline_table",
                "source": "offline_0531",
                "scraped_at": today,
                "remark": (
                    "SVS-Vistek under Allied Vision; offline 0531 (live catalog JS-heavy)"
                    + ("; " + "; ".join(remarks) if remarks else "")
                ),
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue

        def score(x: dict[str, Any]) -> int:
            return sum(
                1
                for f in (
                    "res_w",
                    "sensor",
                    "fps",
                    "interface",
                    "optical_format",
                    "color",
                    "shutter",
                    "pixel_um",
                )
                if x.get(f) not in (None, "")
            )

        if score(r) > score(prev):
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
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))

    jpath = CLEAN_DIR / "svs_cameras.json"
    cpath = CLEAN_DIR / "svs_cameras.csv"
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
                "brand": "SVS-Vistek",
                "count": len(rows),
                "source": "offline_0531 brand=SVS",
                "note": "SVS-Vistek brand under Allied Vision; live list is JS-heavy",
                "family_url": AV_AREA,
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
            write_chips(build_index(with_s), prefix="svs_sensors")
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
        ("lens_mount", "镜头接口"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "SVS面阵"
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
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["U"].width = 48

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "SVS-Vistek — 工业面阵相机（离线 0531；品牌现归属 Allied Vision）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A8"] = "数据来源: 面阵对比分析表0531.xlsx brand=SVS"
    ws2["A9"] = f"系列页: {AV_AREA}/{{exo,fxo,hr,shr}}"
    ws2["A11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "svs_cameras.xlsx"
    out2 = DESKTOP / "SVS_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "SVS_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="SVS-Vistek area-scan adapter")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    args = ap.parse_args()

    rows = load_offline(args.xlsx)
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
    print("[iface]", Counter(r.get("interface") for r in rows).most_common(), flush=True)
    print("[color]", Counter(r.get("color") for r in rows).most_common(), flush=True)
    write_outputs(rows)


if __name__ == "__main__":
    main()
