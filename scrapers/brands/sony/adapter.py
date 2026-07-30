"""
Sony industrial machine vision cameras (XCG / XCL / XCU).

Primary source: Desktop 面阵对比分析表0531.xlsx (brand=SONY).
Optional URL hints: image-sensing-solutions.eu

Usage:
  python -m scrapers.brands.sony.adapter
  python -m scrapers.brands.sony.adapter --xlsx "C:\\path\\to\\面阵对比分析表0531.xlsx"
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
RAW_DIR = _ROOT / "storage" / "raw" / "sony"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")
ISS = "https://www.image-sensing-solutions.eu"


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if m.startswith("XCG-CP") or m.startswith("XCGCP"):
        return "XCG-CP"
    if m.startswith("XCG-CG") or m.startswith("XCGCG"):
        return "XCG-CG"
    if m.startswith("XCG"):
        return "XCG"
    if m.startswith("XCL-SG") or m.startswith("XCLSG"):
        return "XCL-SG"
    if m.startswith("XCL-S") or m.startswith("XCLS"):
        return "XCL-S"
    if m.startswith("XCL-CG") or m.startswith("XCLCG"):
        return "XCL-CG"
    if m.startswith("XCL"):
        return "XCL"
    if m.startswith("XCU"):
        return "XCU"
    return "Sony-MV"


def map_interface(raw: Any, model: str | None = None) -> str | None:
    blob = f"{raw or ''} {model or ''}".upper().replace(" ", "")
    if "U3" in blob or "USB3" in blob:
        return "USB3"
    if "GIGE" in blob or "GIGE" in str(raw or "").upper() or str(raw or "").upper() in {"GE", "GIGE", "千兆"}:
        return "GigE"
    if "CL" in blob or "CAMERALINK" in blob or str(raw or "").upper().strip() in {"CL", "CAMERALINK"}:
        return "CL"
    # model family
    mu = (model or "").upper()
    if mu.startswith("XCU"):
        return "USB3"
    if mu.startswith("XCL"):
        return "CL"
    if mu.startswith("XCG"):
        return "GigE"
    return str(raw).strip() if raw not in (None, "") else None


def map_color(raw: Any, model: str | None = None) -> tuple[str | None, str | None]:
    # Prefer offline sheet color column
    if raw is not None and str(raw).strip() != "":
        s = str(raw).strip()
        if "偏振" in s or "POLAR" in s.upper():
            return "Polarization", "偏振"
        if "黑白" in s or s.upper() in {"M", "MONO", "B/W", "BW"}:
            return "Mono", "黑白"
        if "彩色" in s or s.upper() in {"C", "COLOR", "COLOUR"}:
            return "Color", "彩色"
        n = normalize_color(s)
        if n == "Mono":
            return "Mono", "黑白"
        if n == "Color":
            return "Color", "彩色"
        if n == "Polarization":
            return "Polarization", "偏振"

    m = (model or "").upper()
    if m.startswith("XCG-CP") or "-CP" in m:
        return "Polarization", "偏振"
    # Color suffix: ...C / ...CR after digits (XCG-C30C, XCG-CG160C, XCL-S900C, XCG-U100CR)
    if re.search(r"\dC$|\dCR$", m):
        return "Color", "彩色"
    return "Mono", "黑白"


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
    if isinstance(raw, (int, float)):
        f = float(raw)
        if abs(f - 2 / 3) < 0.02:
            return '2/3"'
        if abs(f - 1 / 2) < 0.02:
            return '1/2"'
        if abs(f - 1 / 3) < 0.02 or abs(f - 0.333) < 0.02:
            return '1/3"'
        if abs(f - 1 / 1.8) < 0.02 or abs(f - 0.556) < 0.02:
            return '1/1.8"'
        if abs(f - 1 / 2.9) < 0.02:
            return '1/2.9"'
        if abs(f - 1.0) < 0.02:
            return '1"'
        if abs(f - 0.5) < 0.02:
            return '1/2"'
        return fix_optical_format(str(raw))
    s = str(raw).strip()
    if re.search(r"mm", s, re.I):
        return s
    return fix_optical_format(s)


def guess_url(model: str) -> str | None:
    """Best-effort family page on ISS Europe."""
    m = (model or "").upper()
    if m.startswith("XCG"):
        return f"{ISS}/gige-vision.html"
    if m.startswith("XCL"):
        return f"{ISS}/digital_interface_camera_link.html"
    if m.startswith("XCU"):
        return f"{ISS}/usb-vision.html"
    return f"{ISS}/machine-vision.html"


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
        if not brand or str(brand).strip().upper() not in {"SONY", "索尼"}:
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
        remarks: list[str] = []
        if disc not in (None, "", 0, "0", "否", "N", "n"):
            remarks.append(f"停产标记={disc}")
        if promo not in (None, "", 0, "0", "否", "N", "n"):
            remarks.append(f"促销标记={promo}")

        vendor = guess_sensor_vendor(sensor_s) if sensor_s else "Sony"
        if sensor_s and (sensor_s.upper().startswith("IMX") or sensor_s.upper().startswith("ICX")):
            vendor = "Sony"

        out.append(
            {
                "model": model,
                "brand": "SONY",
                "brand_en": "Sony",
                "series": series,
                "category": "Machine Vision",
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": vendor,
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
                "lens_mount": "C-mount",  # typical for XCG/XCL industrial; not in 0531
                "url": guess_url(model),
                "docs_url": None,
                "source": "面阵对比分析表0531.xlsx / 品牌=SONY",
                "status": "offline_0531",
                "scraped_at": today,
                "remark": "; ".join(remarks) if remarks else None,
            }
        )
    wb.close()
    print(f"[offline] SONY rows={len(out)} from {path}", flush=True)
    return out


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = (r.get("model") or "").strip().upper()
        if not key:
            continue
        prev = best.get(key)
        if not prev:
            best[key] = r
            continue
        score = lambda x: sum(1 for k in ("res_w", "fps", "sensor", "interface") if x.get(k))
        if score(r) > score(prev):
            best[key] = r
    out = list(best.values())
    out.sort(key=lambda x: (x.get("series") or "", x.get("model") or ""))
    print(f"[dedupe] {len(rows)} → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "sony_cameras.json"
    cpath = CLEAN_DIR / "sony_cameras.csv"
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
                "brand": "SONY",
                "count": len(rows),
                "source": "0531 offline",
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
            write_chips(build_index(with_s), prefix="sony_sensors")
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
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
    ws.title = "SONY面阵"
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
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["S"].width = 40

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "SONY 工业面阵 — XCG(GigE) / XCL(CL) / XCU(USB3)"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有帧率: {sum(1 for r in rows if r.get('fps'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = "数据来源: 面阵对比分析表0531.xlsx 品牌=SONY"
    ws2["A9"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 10):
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

    out1 = CLEAN_DIR / "sony_cameras.xlsx"
    out2 = DESKTOP / "SONY_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "SONY_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Sony industrial MV cameras from 0531")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX, help="path to 0531 xlsx")
    args = ap.parse_args()
    rows = load_offline(args.xlsx)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "sony_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )
    print("[models]", ", ".join(r["model"] for r in clean))


if __name__ == "__main__":
    main()
