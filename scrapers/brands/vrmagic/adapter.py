"""
VRmagic Imaging area-scan adapter.

Official industrial site (vrmagic.com / vrmagic-imaging.com) redirects to
Haag-Streit medical simulators — no live industrial catalog.

Phase 1 source:
  Desktop 面阵对比分析表0531.xlsx brand=VRMagic  (VRmRIC10 series)

Enrichment from public VRmRIC10-X user guide (Pyramid Imaging PDF):
  - Interface: 2.5/5/10 Gigabit Ethernet (normalize 10GigE)
  - Shutter: Global
  - Chromaticity: Monochrome or color (optional color expansion)

Usage:
  python -m scrapers.brands.vrmagic.adapter
  python -m scrapers.brands.vrmagic.adapter --no-expand-color
  python -m scrapers.brands.vrmagic.adapter --xlsx "C:\\path\\to\\面阵对比分析表0531.xlsx"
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
RAW_DIR = _ROOT / "storage" / "raw" / "vrmagic"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# Known VRmRIC10 family from offline + user guide (mono base → sensor)
# User guide confirms VRmRIC10-58: IMX253, 4096x3000, 64 fps, mono or color
GUIDE_URL = "https://pyramidimaging.com/uploads/Media/5538.pdf"  # public user guide


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    if "RIC10" in m or m.startswith("VRMRIC10"):
        return "VRmRIC10"
    if m.startswith("VRMC") or m.startswith("VRMC"):
        return "VRmC"
    if m.startswith("VRM"):
        pref = re.match(r"(VRM[A-Z0-9]+)", m)
        return pref.group(1) if pref else "VRmagic"
    return "VRmagic"


def map_interface(raw: Any) -> str | None:
    if raw is None or str(raw).strip() == "":
        return None
    s = str(raw).strip().lower().replace(" ", "")
    if s in {"10g", "10gige", "10gig", "10gigevision"}:
        return "10GigE"
    if s in {"5g", "5gige"}:
        return "5GigE"
    if s in {"2.5g", "2.5gige"}:
        return "2.5GigE"
    if "gige" in s:
        return "GigE"
    if s in {"u3", "usb3"}:
        return "USB3"
    if s in {"cl", "cameralink"}:
        return "CL"
    return str(raw).strip()


def map_color(raw: Any, model: str | None = None) -> tuple[str | None, str | None]:
    m = (model or "").upper()
    # suffix C = color, M = mono (VRmRIC10-58M / 58C)
    if re.search(r"\dC$", m) or m.endswith("C"):
        # avoid matching RIC
        if re.search(r"-\d+C$", m) or re.search(r"\dC$", m):
            return "Color", "彩色"
    if re.search(r"-\d+M$", m) or re.search(r"\dM$", m):
        return "Mono", "黑白"
    n = normalize_color(str(raw) if raw is not None else None)
    if n == "Mono":
        return "Mono", "黑白"
    if n == "Color":
        return "Color", "彩色"
    if raw is not None:
        s = str(raw).strip()
        if "黑白" in s or s.upper() in {"M", "MONO", "B/W"}:
            return "Mono", "黑白"
        if "彩色" in s or s.upper() in {"C", "COLOR"}:
            return "Color", "彩色"
    return None, None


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
    for row in ws.iter_rows(min_row=2, values_only=True):
        brand = cell(row, "品牌")
        if not brand or "vrmagic" not in str(brand).lower():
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
        sensor_s = str(sensor).strip() if sensor else None
        color, color_zh = map_color(cell(row, "颜色"), model)
        optical = fix_optical_format(cell(row, "光学接口"))
        # excel may store 2/3 as 0.666 float
        if optical is None and cell(row, "光学接口") is not None:
            try:
                f = float(cell(row, "光学接口"))
                # 0.666≈2/3, 1.1 stays, 1≈1"
                if abs(f - 2 / 3) < 0.02:
                    optical = '2/3"'
                elif abs(f - 1.1) < 0.05:
                    optical = '1.1"'
                elif abs(f - 1.0) < 0.05:
                    optical = '1"'
                else:
                    optical = fix_optical_format(str(f))
            except (TypeError, ValueError):
                pass

        out.append(
            {
                "model": model,
                "brand": "VRMagic",
                "series": series_from_model(model),
                "category": series_from_model(model),
                "product_name": model,
                "sensor": sensor_s,
                "sensor_raw": sensor_s,
                "chip_vendor_guess": guess_sensor_vendor(sensor_s),
                "res_w": res_w,
                "res_h": res_h,
                "res_text": res_text,
                "pixel_um": parse_pixel_um(cell(row, "像元大小")),
                "optical_format": optical,
                "shutter": normalize_shutter(cell(row, "曝光模式")) or "Global",
                "color": color,
                "color_zh": color_zh,
                "mp": parse_mp(cell(row, "像素数")),
                "fps": parse_fps(cell(row, "帧率")),
                "interface": map_interface(cell(row, "接口")) or "10GigE",
                "lens_mount": None,
                "url": None,
                "docs_url": GUIDE_URL,
                "source": "offline_0531",
                "status": "offline_table",
                "scraped_at": date.today().isoformat(),
                "remark": "VRmRIC10 industrial line; official site redirected to medical",
            }
        )
    print(f"[offline] rows={len(out)}", flush=True)
    return out


def expand_color_variants(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """If only mono *M exists, add *C color twin (sensor supports mono/color per guide)."""
    existing = {(r.get("model") or "").upper() for r in rows}
    extra: list[dict[str, Any]] = []
    for r in rows:
        model = r.get("model") or ""
        if r.get("color") != "Mono":
            continue
        # VRmRIC10-58M → VRmRIC10-58C
        m = re.match(r"(.+?)(\d+)M$", model, re.I)
        if not m:
            continue
        color_model = f"{m.group(1)}{m.group(2)}C"
        if color_model.upper() in existing:
            continue
        twin = dict(r)
        twin["model"] = color_model
        twin["product_name"] = color_model
        twin["color"] = "Color"
        twin["color_zh"] = "彩色"
        twin["status"] = "offline_expanded"
        twin["source"] = "offline_0531+user_guide_color"
        twin["remark"] = (
            (r.get("remark") or "")
            + "; color variant expanded (guide: monochrome or color)"
        ).strip("; ")
        extra.append(twin)
        existing.add(color_model.upper())
    if extra:
        print(f"[expand] color variants={len(extra)}", flush=True)
    return rows + extra


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "").upper())
        if not key:
            continue
        if key not in best:
            best[key] = r
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return list(best.values())


def write_outputs(rows: list[dict[str, Any]]) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("series") or "", r.get("model") or ""))

    jpath = CLEAN_DIR / "vrmagic_cameras.json"
    cpath = CLEAN_DIR / "vrmagic_cameras.csv"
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
                "brand": "VRMagic",
                "count": len(rows),
                "source": "offline_0531 (+ color expand from VRmRIC10-X guide)",
                "note": "Official industrial web catalog unavailable (site → Haag-Streit medical)",
                "docs": GUIDE_URL,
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
            write_chips(build_index(with_s), prefix="vrmagic_sensors")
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
        ("docs_url", "文档"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "VRMagic面阵"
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
    ws.column_dimensions["A"].width = 20

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "VRmagic Imaging — VRmRIC10 工业面阵（离线为主）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有传感器: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A5"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A6"] = f"有帧率: {sum(1 for r in rows if r.get('fps') is not None)}"
    ws2["A7"] = "说明: 官网工业站已关闭/重定向；数据来自 0531 + VRmRIC10-X User Guide"
    ws2["A8"] = f"文档: {GUIDE_URL}"
    ws2["A10"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 11):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D10"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 11):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G10"] = "颜色分布"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 11):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J10"] = "数据状态"
    for i, (k, v) in enumerate(Counter(r.get("status") for r in rows).most_common(), 11):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "vrmagic_cameras.xlsx"
    out2 = DESKTOP / "VRMagic_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "VRMagic_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="VRmagic VRmRIC10 from offline 0531")
    ap.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    ap.add_argument(
        "--no-expand-color",
        action="store_true",
        help="do not expand mono models to color twins",
    )
    args = ap.parse_args()

    rows = load_offline(args.xlsx)
    if not args.no_expand_color:
        rows = expand_color_variants(rows)
    rows = dedupe(rows)
    write_outputs(rows)

    clean = json.loads((CLEAN_DIR / "vrmagic_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    print("[summary] status", Counter(r.get("status") for r in clean))
    print("[summary] models", [r["model"] for r in clean])
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"fps={sum(1 for r in clean if r.get('fps') is not None)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
