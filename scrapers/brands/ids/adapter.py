"""
IDS Imaging Development Systems — area-scan camera adapter (offline).

Official store is Cloudflare-blocked. Phase 1 imports brand=IDS rows from the
internal comparison workbook 面阵对比分析表0531.xlsx (sheet 总表).

Usage:
  python -m scrapers.brands.ids.adapter
  python -m scrapers.brands.ids.adapter --xlsx "C:\\Users\\22082\\Desktop\\面阵对比分析表0531.xlsx"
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
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

DEFAULT_XLSX = Path(r"C:\Users\22082\Desktop\面阵对比分析表0531.xlsx")
RAW_DIR = _ROOT / "storage" / "raw" / "ids"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

# 0531 interface shorthand
IFACE_LOCAL = {
    "u3": "USB3",
    "u2": "USB2",
    "usb2": "USB2",
    "usb 2.0": "USB2",
    "gige": "GigE",
    "gigE": "GigE",
}


def series_from_model(model: str) -> str:
    """UI-3260SE-M → UI-SE; U3-3890CP-C → U3-CP; GV-5880FA-M → GV-FA."""
    m = (model or "").strip().upper()
    m2 = re.match(r"([A-Z0-9]+)-(\d+)([A-Z]+)", m)
    if m2:
        return f"{m2.group(1)}-{m2.group(3)}"
    pref = m.split("-")[0] if m else "IDS"
    return pref or "IDS"


def map_interface(raw: Any) -> str | None:
    if raw is None or str(raw).strip() == "":
        return None
    s = str(raw).strip()
    key = s.lower()
    if key in IFACE_LOCAL:
        return IFACE_LOCAL[key]
    return normalize_interface(s) or s


def map_optical(raw: Any) -> str | None:
    o = fix_optical_format(raw)
    if not o:
        return None
    if o.startswith("DATE_CORRUPT"):
        return o
    # ensure inch mark for bare fraction / decimal (1/1.8, 1.1)
    if not o.endswith('"') and re.fullmatch(r"[\d./]+", o):
        return f'{o}"'
    return o


def map_color(raw: Any, model: str) -> tuple[str | None, str | None]:
    if raw is not None and str(raw).strip():
        c = normalize_color(str(raw))
        if c == "Color":
            return "Color", "彩色"
        if c == "Mono":
            return "Mono", "黑白"
        if c:
            return c, str(raw).strip()
    # model suffix -C / -M
    mu = (model or "").upper()
    if re.search(r"-C(?:-|$)", mu) or mu.endswith("-C"):
        return "Color", "彩色"
    if re.search(r"-M(?:-|$)", mu) or mu.endswith("-M"):
        return "Mono", "黑白"
    return None, None


def map_shutter(raw: Any) -> str | None:
    if raw is None or str(raw).strip() == "":
        return None
    return normalize_shutter(str(raw).strip())


def map_mp(raw: Any, res_w: int | None, res_h: int | None) -> float | None:
    if raw is not None and str(raw).strip():
        s = str(raw).strip().upper().replace("MP", "M")
        # 6.3M / 2M
        m = re.search(r"([\d.]+)\s*M", s)
        if m:
            return float(m.group(1))
        v = parse_mp(raw)
        if v is not None:
            return v
    if res_w and res_h:
        return round(res_w * res_h / 1e6, 2)
    return None


def _header_index(headers: list[str]) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, h in enumerate(headers):
        key = (h or "").strip()
        if key and key not in idx:
            idx[key] = i
    return idx


def _cell(row: tuple[Any, ...], idx: dict[str, int], *names: str) -> Any:
    for n in names:
        if n in idx:
            return row[idx[n]]
    return None


def load_ids_rows(xlsx: Path) -> list[dict[str, Any]]:
    if not xlsx.is_file():
        raise FileNotFoundError(f"workbook not found: {xlsx}")

    wb = load_workbook(xlsx, read_only=True, data_only=True)
    if "总表" not in wb.sheetnames:
        raise ValueError(f"sheet 总表 missing in {xlsx.name}: {wb.sheetnames}")
    ws = wb["总表"]
    it = ws.iter_rows(values_only=True)
    header_row = next(it)
    headers = [str(c).strip() if c is not None else "" for c in header_row]
    idx = _header_index(headers)
    if "品牌" not in idx or "型号" not in idx:
        raise ValueError(f"expected 品牌/型号 columns, got {headers[:15]}")

    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    skipped_promo = skipped_disc = 0

    for raw in it:
        brand = _cell(raw, idx, "品牌")
        if not brand or str(brand).strip().upper() != "IDS":
            continue

        # Phase 1: skip promo / discontinued when marked
        promo = _cell(raw, idx, "是否促销")
        if promo is not None and str(promo).strip() not in ("", "0", "否", "N", "n", "False"):
            skipped_promo += 1
            continue
        disc = _cell(raw, idx, "是否停产")
        if disc is not None and str(disc).strip() not in ("", "0", "否", "N", "n", "False"):
            skipped_disc += 1
            continue

        model = str(_cell(raw, idx, "型号") or "").strip()
        if not model:
            continue

        res_raw = _cell(raw, idx, "分辨率")
        res_w = res_h = res_text = None
        if res_raw is not None:
            res_w, res_h, res_text = parse_resolution_hv(
                str(res_raw).replace("*", "x").replace("×", "x").replace("X", "x")
            )
            if res_w and res_h:
                mp_est = res_w * res_h / 1e6
                if res_w > 20000 or res_h > 20000 or mp_est > 250 or res_w < 64:
                    res_w = res_h = res_text = None

        sensor = str(_cell(raw, idx, "传感器") or "").strip() or None
        color, color_zh = map_color(_cell(raw, idx, "颜色"), model)
        shutter = map_shutter(_cell(raw, idx, "曝光模式"))
        pixel = parse_pixel_um(_cell(raw, idx, "像元大小"))
        optical = map_optical(_cell(raw, idx, "光学接口"))
        fps = parse_fps(_cell(raw, idx, "帧率"))
        iface = map_interface(_cell(raw, idx, "接口"))
        mp = map_mp(_cell(raw, idx, "像素数"), res_w, res_h)

        rows.append(
            {
                "model": model,
                "brand": "IDS",
                "series": series_from_model(model),
                "product_name": model,
                "sensor": sensor,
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
                "url": None,
                "docs_url": None,
                "source": f"面阵对比分析表0531.xlsx#总表",
                "status": "offline_0531",
                "scraped_at": scraped_at,
                "remark": "官网 Cloudflare 不可达；离线对比表导入",
            }
        )

    wb.close()
    print(
        f"[load] IDS raw={len(rows)} skip_promo={skipped_promo} skip_disc={skipped_disc}",
        flush=True,
    )
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep first occurrence per model (case-insensitive); note dup count."""
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dups = 0
    for r in rows:
        key = (r.get("model") or "").upper()
        if not key:
            continue
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        out.append(r)
    if dups:
        print(f"[dedupe] dropped {dups} duplicate model rows → {len(out)}", flush=True)
    return out


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    rows = dedupe(rows)

    jpath = CLEAN_DIR / "ids_cameras.json"
    cpath = CLEAN_DIR / "ids_cameras.csv"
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

    # snapshot source path for audit
    meta = {
        "brand": "IDS",
        "count": len(rows),
        "scraped_at": rows[0]["scraped_at"] if rows else None,
        "source": "offline_0531",
    }
    (RAW_DIR / "import_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        write_chips(
            build_index([r for r in rows if r.get("sensor")]),
            prefix="ids_sensors",
        )
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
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
    ws.title = "IDS面阵"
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
    ws.column_dimensions["E"].width = 14

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "IDS Imaging — 面阵工业相机（离线对比表导入）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A7"] = f"有光学尺寸: {sum(1 for r in rows if r.get('optical_format') and not str(r.get('optical_format')).startswith('DATE'))}"
    ws2["A8"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A9"] = "数据来源: 面阵对比分析表0531.xlsx / 总表 / 品牌=IDS"
    ws2["A10"] = "备注: 官网 Cloudflare 不可达；无产品页 URL；镜头接口表中无"
    ws2["A12"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(25), 13):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D12"] = "接口分布"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 13):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G12"] = "曝光分布"
    for i, (k, v) in enumerate(Counter(r.get("shutter") for r in rows).most_common(), 13):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v

    out1 = CLEAN_DIR / "ids_cameras.xlsx"
    out2 = DESKTOP / "IDS_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "IDS_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Import IDS area-scan cameras from 0531 workbook")
    ap.add_argument(
        "--xlsx",
        type=Path,
        default=DEFAULT_XLSX,
        help="path to 面阵对比分析表0531.xlsx",
    )
    args = ap.parse_args()
    rows = load_ids_rows(args.xlsx)
    write_outputs(rows)
    n = len(dedupe(rows))  # already deduped in write; recount from clean for summary
    # re-read after write for accurate summary
    clean = json.loads((CLEAN_DIR / "ids_cameras.json").read_text(encoding="utf-8"))
    print("[summary] series", Counter(r.get("series") for r in clean).most_common(12))
    print("[summary] interface", Counter(r.get("interface") for r in clean))
    print("[summary] shutter", Counter(r.get("shutter") for r in clean))
    print("[summary] color", Counter(r.get("color") for r in clean))
    optic_bad = sum(
        1
        for r in clean
        if str(r.get("optical_format") or "").startswith("DATE")
    )
    print(
        f"[summary] n={len(clean)} res={sum(1 for r in clean if r.get('res_w'))} "
        f"shutter={sum(1 for r in clean if r.get('shutter'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"sensor={sum(1 for r in clean if r.get('sensor'))} "
        f"optical_ok={sum(1 for r in clean if r.get('optical_format')) - optic_bad} "
        f"optical_date_corrupt={optic_bad}",
        flush=True,
    )


if __name__ == "__main__":
    main()
