"""
Hikrobot (海康机器人) area-scan camera adapter.

Usage:
  python -m scrapers.brands.hikrobot.adapter
  python -m scrapers.brands.hikrobot.adapter --skip-detail
  python -m scrapers.brands.hikrobot.adapter --max-pages 2 --size 20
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
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import (  # noqa: E402
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)

BASE = "https://www.hikrobotics.com"
LIST_URL = f"{BASE}/cn/Api/Foreground/Vision/VisionProductContent"
DETAIL_URL = f"{BASE}/cn/Api/Foreground/Vision/VisionProductConfig"
TYPE_URL = f"{BASE}/cn/Api/Foreground/Vision/VisionProductType"

FIRST_MODULE = "27"  # 工业相机
# 面阵系列（可扩展）
AREA_SERIES = {
    259: "工业面阵全系列",  # master list — use this for full dump
    355: "CT",
    249: "CS",
    283: "CU",
    44: "CH",
    96: "CB",
    42: "CE",
    43: "CA",
    # exclude 45 CL line scan, 287 CI IR unless wanted
}

RAW_DIR = _ROOT / "storage" / "raw" / "hikrobot"
CLEAN_DIR = _ROOT / "storage" / "clean"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": BASE,
        "Referer": f"{BASE}/cn/machinevision/visionproduct/?typeId=27&id=259",
    }
)


def series_from_model(model: str) -> str | None:
    m = (model or "").upper()
    # MV-CT / MV-CS / MV-CA / MV-CH / MV-CE / MV-CU / MV-CB / MV-CI / MVGL
    for code, name in [
        ("MV-CT", "CT"),
        ("MV-CS", "CS"),
        ("MV-CA", "CA"),
        ("MV-CH", "CH"),
        ("MV-CE", "CE"),
        ("MV-CU", "CU"),
        ("MV-CB", "CB"),
        ("MV-CI", "CI"),
        ("MVGL", "MVGL"),
        ("MV-GL", "MVGL"),
    ]:
        if m.startswith(code) or code.replace("-", "") in m.replace("-", ""):
            if code == "MVGL" and "MVGL" in m:
                return "MVGL"
            if m.startswith(code):
                return name
    # secondary from productModel mid
    m2 = re.search(r"MV-([A-Z]{2})", model or "", re.I)
    return m2.group(1).upper() if m2 else None


def color_from_model(model: str) -> str | None:
    """Hikrobot: GM/UM mono, GC/UC color; also -M / -C patterns."""
    m = (model or "").upper()
    # common suffixes
    if re.search(r"(GM|UM|TM|XM|BM|KM|PM)(\d|$|-)", m):
        return "Mono"
    if re.search(r"(GC|UC|TC|XC|BC|KC|PC)(\d|$|-)", m):
        return "Color"
    # GM01 / GC01 style
    if re.search(r"G?M\d{2}", m) and not re.search(r"G?C\d{2}", m):
        if "GM" in m or re.search(r"[^A-Z]M\d{2}", m):
            pass
    if "GM" in m or "UM" in m or "TM" in m or "XM" in m:
        # if both present, later letter near end wins
        pass
    # prefer end token
    end = re.search(r"([MGUCXTP]{1,2})(\d{0,2})(-[A-Z0-9]+)?$", m.replace("_", "-"))
    # simpler: last GM/GC/UM/UC occurrence
    tokens = re.findall(r"(GM|GC|UM|UC|TM|TC|XM|XC|BM|BC)", m)
    if tokens:
        t = tokens[-1]
        return "Mono" if t.endswith("M") else "Color"
    if "黑白" in (model or ""):
        return "Mono"
    if "彩色" in (model or ""):
        return "Color"
    return None


def color_from_cn(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if "黑白" in v or v.lower() in ("mono", "m"):
        return "Mono"
    if "彩色" in v or v.lower() in ("color", "c"):
        return "Color"
    if "近红外" in v or "nir" in v.lower():
        return "NIR"
    if "短波" in v or "swir" in v.lower():
        return "SWIR"
    return v


def normalize_hik_lens(value: str | None) -> str | None:
    """Collapse long 镜头接口 text to short mount type."""
    if not value:
        return None
    s = value.strip()
    if s in {"无", "无镜头接口", "-"}:
        return "No-mount"
    low = s.lower().replace(" ", "")
    if re.search(r"\bc-?mount\b|c口", s, re.I) and not re.search(r"cs-?mount|cs口", s, re.I):
        # pure C only if not dual M58/F
        if "m58" not in low and "m72" not in low and "m42" not in low and "f口" not in low:
            return "C-mount"
    if re.search(r"cs-?mount|cs口", s, re.I):
        return "CS-mount"
    if re.search(r"s-?mount|m12", s, re.I):
        return "S-mount"
    if re.search(r"f口|f-?mount", s, re.I) and "m72" not in low and "m42" not in low:
        return "F-mount"
    m = re.search(r"(M\d+\s*[*x×]\s*[\d.]+)", s, re.I)
    if m:
        return m.group(1).replace(" ", "").replace("×", "*").replace("x", "*")
    m = re.search(r"(M\d+)", s, re.I)
    if m:
        return m.group(1).upper()
    # keep short
    return s.split(";")[0].split("，")[0][:40]


def shutter_from_sensor_type(value: str | None) -> str | None:
    if not value:
        return None
    v = value.replace("，", ",").lower()
    if "全局" in value or "global" in v:
        if "卷帘" in value or "rolling" in v:
            return "Global & Rolling"
        return "Global"
    if "卷帘" in value or "rolling" in v:
        return "Rolling"
    return None


def parse_list_page(secondary_id: int, page: int, size: int) -> dict[str, Any]:
    body = {
        "firstModuleId": FIRST_MODULE,
        "page": page,
        "secondaryModuleId": str(secondary_id),
        "size": size,
        "screening": [],
        "showEol": False,
    }
    r = SESSION.post(LIST_URL, json=body, timeout=90)
    r.raise_for_status()
    return r.json()


def parse_detail(product_id: int) -> dict[str, str]:
    r = SESSION.get(f"{DETAIL_URL}?id={product_id}", timeout=60)
    r.raise_for_status()
    data = r.json().get("data") or []
    out: dict[str, str] = {}
    for item in data:
        name = (item.get("name") or "").strip()
        val = item.get("value")
        if name and val is not None:
            out[name] = str(val).strip()
    return out


def map_row(
    rec: dict[str, Any],
    cfg: list[Any] | None,
    display_names: list[str],
    series_name: str | None,
    scraped_at: str,
) -> dict[str, Any]:
    model = (rec.get("productModel") or "").strip()
    name = rec.get("productName") or ""
    pid = rec.get("id")

    # zip config columns
    colmap: dict[str, Any] = {}
    if cfg and display_names:
        for i, dn in enumerate(display_names):
            if i < len(cfg):
                colmap[dn] = cfg[i]

    sensor = colmap.get("传感器型号")
    res_raw = colmap.get("分辨率")
    fps_raw = colmap.get("最大帧率")
    iface = colmap.get("数据接口")
    color_cn = colmap.get("黑白/彩色")

    res_w, res_h, res_text = parse_resolution_hv(
        str(res_raw).replace("×", "x").replace(" ", "") if res_raw else None
    )
    color = color_from_cn(str(color_cn) if color_cn else None) or color_from_model(model)
    series = series_from_model(model) or series_name

    return {
        "model": model,
        "brand": "海康机器人",
        "series": series,
        "product_id": pid,
        "product_name": name,
        "sensor": sensor,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": None,
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": (
            "黑白"
            if color == "Mono"
            else (
                "彩色"
                if color == "Color"
                else (color_cn if color_cn else None)
            )
        ),
        "mp": round(res_w * res_h / 1e6, 2) if res_w and res_h else None,
        "fps": parse_fps(fps_raw),
        "interface": normalize_interface(str(iface)) if iface else (str(iface) if iface else None),
        "lens_mount": None,
        "product_trends": rec.get("productTrends"),
        "url": f"{BASE}/cn/machinevision/productdetail/?id={pid}" if pid else None,
        "source": "hikrobotics.com/VisionProductContent",
        "status": "list_only",
        "scraped_at": scraped_at,
        "remark": None,
    }


def apply_detail(row: dict[str, Any], detail: dict[str, str]) -> None:
    if not detail:
        return
    # sensor
    if detail.get("传感器型号"):
        row["sensor"] = detail["传感器型号"]
    if detail.get("分辨率"):
        w, h, t = parse_resolution_hv(detail["分辨率"].replace("×", "x"))
        if w:
            row["res_w"], row["res_h"], row["res_text"] = w, h, t
            row["mp"] = round(w * h / 1e6, 2)
    if detail.get("像元尺寸"):
        row["pixel_um"] = parse_pixel_um(detail["像元尺寸"])
    if detail.get("靶面尺寸"):
        row["optical_format"] = detail["靶面尺寸"].replace("”", '"').replace("″", '"')
    if detail.get("最大帧率"):
        row["fps"] = parse_fps(detail["最大帧率"]) or row.get("fps")
    if detail.get("数据接口"):
        # long text — take first token
        iface = detail["数据接口"].split("(")[0].split("兼容")[0].strip()
        row["interface"] = normalize_interface(iface) or iface
    if detail.get("黑白/彩色"):
        c = color_from_cn(detail["黑白/彩色"])
        if c:
            row["color"] = c
            row["color_zh"] = (
                "黑白" if c == "Mono" else ("彩色" if c == "Color" else detail["黑白/彩色"])
            )
    if detail.get("镜头接口"):
        row["lens_mount"] = normalize_hik_lens(detail["镜头接口"])
    if detail.get("传感器型号"):
        sn = detail["传感器型号"].strip()
        m = re.match(
            r"^(Sony|Gpixel|onsemi|OnSemi|ams|CMOSIS|Teledyne|e2v)\s+(.+)$",
            sn,
            re.I,
        )
        if m:
            row["chip_vendor"] = m.group(1)
            row["sensor"] = m.group(2).strip()
        else:
            row["sensor"] = sn
    # shutter from 传感器类型
    sh = shutter_from_sensor_type(detail.get("传感器类型"))
    if sh:
        row["shutter"] = sh
    row["status"] = "list+detail"
    row["source"] = "hikrobotics.com/VisionProductContent+Config"


def fetch_all_list(secondary_id: int, size: int, max_pages: int | None, sleep_s: float) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    first = parse_list_page(secondary_id, 1, size)
    if first.get("status") != "success":
        raise RuntimeError(f"list failed: {first}")
    data = first["data"]
    content = data["VisionProductContent"]
    total = content.get("total") or 0
    pages = content.get("pages") or 1
    if max_pages is not None:
        pages = min(pages, max_pages)
    display = sorted(data.get("VisionConfigDisplay") or [], key=lambda x: x.get("sort") or 0)
    display_names = [d["name"] for d in display]
    series_name = AREA_SERIES.get(secondary_id)

    print(f"[list] series={secondary_id} total={total} pages={pages} size={size}")
    print(f"[list] columns={display_names}")

    rows: list[dict[str, Any]] = []

    def consume(page_no: int, payload: dict) -> None:
        d = payload["data"]
        records = (d.get("VisionProductContent") or {}).get("records") or []
        configs = d.get("VisionProductConfig") or []
        (RAW_DIR / f"list_{secondary_id}_p{page_no:03d}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        for i, rec in enumerate(records):
            cfg = configs[i] if i < len(configs) else None
            rows.append(map_row(rec, cfg, display_names, series_name, scraped_at))
        print(f"[list] page {page_no}/{pages} +{len(records)} cum={len(rows)}")

    consume(1, first)
    for page in range(2, pages + 1):
        time.sleep(sleep_s)
        payload = parse_list_page(secondary_id, page, size)
        consume(page, payload)
    return rows


def enrich_details(rows: list[dict[str, Any]], sleep_s: float, max_detail: int | None) -> None:
    n = len(rows) if max_detail is None else min(max_detail, len(rows))
    print(f"[detail] fetching config for {n} products…")
    for i in range(n):
        r = rows[i]
        pid = r.get("product_id")
        if not pid:
            continue
        try:
            detail = parse_detail(int(pid))
            apply_detail(r, detail)
        except Exception as e:
            r["status"] = f"detail_err:{type(e).__name__}"
        if (i + 1) % 25 == 0 or i + 1 == n:
            print(f"[detail] {i+1}/{n}")
        time.sleep(sleep_s)


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    # dedupe by model
    seen = set()
    deduped = []
    for r in rows:
        m = r.get("model")
        if not m or m in seen:
            continue
        seen.add(m)
        deduped.append(r)
    rows = deduped

    jpath = CLEAN_DIR / "hikrobot_cameras.json"
    cpath = CLEAN_DIR / "hikrobot_cameras.csv"
    jpath.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r.keys():
            if k not in fields:
                fields.append(k)
    with cpath.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[out] {jpath} ({len(rows)})")
    print(f"[out] {cpath}")

    # reverse sensors
    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        chips = build_index(rows)
        write_chips(chips, prefix="hikrobot_sensors")
    except Exception as e:
        print(f"[chip] skip {e}")

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("sensor", "传感器"),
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
        ("product_trends", "产品状态"),
        ("product_name", "产品名称"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "海康面阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="C00000")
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
    for c, (_, lab) in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(c)].width = min(28, max(10, len(lab) * 2 + 4))

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "海康机器人 工业面阵相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有镜头口: {sum(1 for r in rows if r.get('lens_mount'))}"
    ws2["A7"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 8):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "hikrobot_cameras.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "海康_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}")
    except PermissionError:
        alt = Path(r"C:\Users\22082\Desktop") / "海康_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}")
    print(f"[out] {out1}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--series-id", type=int, default=259, help="259=面阵全系列")
    ap.add_argument("--size", type=int, default=50)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--skip-detail", action="store_true")
    ap.add_argument("--max-detail", type=int, default=None)
    ap.add_argument("--list-sleep", type=float, default=0.35)
    ap.add_argument("--detail-sleep", type=float, default=0.25)
    args = ap.parse_args()

    rows = fetch_all_list(args.series_id, args.size, args.max_pages, args.list_sleep)
    if not args.skip_detail:
        enrich_details(rows, args.detail_sleep, args.max_detail)

    write_outputs(rows)
    print("[summary] series", Counter(r.get("series") for r in rows).most_common(12))
    print("[summary] color", Counter(r.get("color") for r in rows))
    print(
        f"[summary] res={sum(1 for r in rows if r.get('res_w'))}/{len(rows)} "
        f"shutter={sum(1 for r in rows if r.get('shutter'))} "
        f"lens={sum(1 for r in rows if r.get('lens_mount'))}"
    )


if __name__ == "__main__":
    main()
