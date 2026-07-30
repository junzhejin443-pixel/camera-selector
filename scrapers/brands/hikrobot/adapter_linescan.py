"""
Hikrobot (海康机器人) line-scan / CIS adapter.

Sources:
  secondaryModuleId=45  CL系列工业线阵相机
  secondaryModuleId=377 CIS微距工业相机

Does NOT overwrite area-scan hikrobot_cameras.*.

Usage:
  python -m scrapers.brands.hikrobot.adapter_linescan
  python -m scrapers.brands.hikrobot.adapter_linescan --skip-detail
  python -m scrapers.brands.hikrobot.adapter_linescan --from-cache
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
    parse_fps,
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

# reuse color / lens helpers from area adapter
from scrapers.brands.hikrobot.adapter import (  # noqa: E402
    color_from_cn,
    color_from_model,
    normalize_hik_lens,
    shutter_from_sensor_type,
)

BASE = "https://www.hikrobotics.com"
LIST_URL = f"{BASE}/cn/Api/Foreground/Vision/VisionProductContent"
DETAIL_URL = f"{BASE}/cn/Api/Foreground/Vision/VisionProductConfig"
FIRST_MODULE = "27"

LINE_SERIES = {
    45: "CL",
    377: "CIS",
}

RAW_DIR = _ROOT / "storage" / "raw" / "hikrobot"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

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
        "Referer": f"{BASE}/cn/machinevision/visionproduct/?typeId=27&id=45",
    }
)


def series_from_model(model: str, fallback: str | None = None) -> str:
    m = (model or "").upper()
    if m.startswith("MV-CIS") or "CIS" in m:
        return "CIS"
    if m.startswith("MV-CL") or re.search(r"\bCL\d", m):
        return "CL"
    return fallback or "线阵"


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    """Parse 最大行频 → (kHz, original text)."""
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s or s in {"-", "—", "无"}:
        return None, s
    # first number, prefer kHz unit
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if not m:
        return None, s
    try:
        val = float(m.group(1))
    except ValueError:
        return None, s
    unit = (m.group(2) or "khz").lower().replace(" ", "")
    if unit == "hz" and val >= 1000:
        val = val / 1000.0
    return val, s


def parse_pixel_line(raw: str | None) -> float | None:
    """Line-scan pixel may be '10 μm × 180 μm' (along-track tall) — use first dim."""
    if not raw:
        return None
    s = str(raw).replace("×", "x").replace("X", "x").replace("*", "x")
    m = re.search(r"([\d.]+)\s*(?:μm|um)?\s*x\s*([\d.]+)", s, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return parse_pixel_um(s)


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    low = s.lower().replace(" ", "")
    # take primary before 兼容
    primary = re.split(r"兼容|,|，", s)[0].strip()
    pl = primary.lower().replace(" ", "")
    # fiber / optical (Hikrobot XoF / LC)
    if (
        "xoflink" in low
        or "xof" in low
        or "光口" in s
        or "光纤" in s
        or re.search(r"\blc\b|2lc", low)
    ):
        if "2lc" in low or "2link" in low or "2联" in s:
            return "Fiber-2LC"
        return "Fiber-LC"
    if "cameralink" in low or "camera link" in s.lower() or pl in {
        "cl",
        "base",
        "medium",
        "full",
    }:
        return "CL"
    if "cxp-12" in low or "cxp12" in low:
        return "CXP12"
    if "cxp-6" in low or "cxp6" in low:
        return "CXP6"
    if "coaxpress" in low or "cxp" in low:
        return "CXP"
    if "10gige" in low or "10ge" in low or "10gig" in low or "10000mbit" in low:
        return "10GigE"
    if "5gige" in low or "5ge" in low or "5000mbit" in low:
        return "5GigE"
    if "2.5" in low and ("gige" in low or "gigabit" in low or "2500mbit" in low):
        return "2.5GigE"
    if (
        "gige" in low
        or "gigabit ethernet" in low
        or "千兆" in s
        or "1000mbit" in low
    ):
        return "GigE"
    if "usb3" in low or "u3v" in low or "usb 3" in s.lower():
        return "USB3"
    if "usb2" in low:
        return "USB2"
    return normalize_interface(primary) or primary[:40]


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
    secondary_id: int,
) -> dict[str, Any]:
    model = (rec.get("productModel") or "").strip()
    name = rec.get("productName") or ""
    pid = rec.get("id")

    colmap: dict[str, Any] = {}
    if cfg and display_names:
        for i, dn in enumerate(display_names):
            if i < len(cfg):
                colmap[dn] = cfg[i]

    sensor = colmap.get("传感器型号")
    res_raw = colmap.get("分辨率")
    pixel_raw = colmap.get("像元尺寸")
    iface = colmap.get("数据接口")
    color_cn = colmap.get("黑白/彩色")
    # list may use 最大帧率 or nothing; line rate often only on detail
    rate_raw = colmap.get("最大行频") or colmap.get("行频") or colmap.get("最大帧率")

    res_w, res_h, res_text = parse_resolution_hv(
        str(res_raw).replace("×", "x").replace(" ", "") if res_raw else None
    )
    # line scan: height is TDI stages or 1
    line_rate_khz, line_rate_text = parse_line_rate(str(rate_raw) if rate_raw else None)
    # if rate came from 最大帧率 and looks like fps for multi-line, still store
    if line_rate_khz is None and rate_raw:
        # "66.6 kHz" already handled; pure number without unit as kHz for line
        fps = parse_fps(rate_raw)
        if fps and fps > 100:  # likely mislabeled kHz-ish? keep as text only
            line_rate_text = str(rate_raw)
        elif fps:
            line_rate_text = str(rate_raw)

    color = color_from_cn(str(color_cn) if color_cn else None) or color_from_model(model)
    series = series_from_model(model, series_name)

    pixel = parse_pixel_line(str(pixel_raw) if pixel_raw else None)

    return {
        "model": model,
        "brand": "海康机器人",
        "brand_en": "Hikrobot",
        "series": series,
        "category": "线阵" if series != "CIS" else "CIS线阵",
        "scan_type": "line-scan" if series != "CIS" else "CIS",
        "product_id": pid,
        "product_name": name,
        "sensor": sensor,
        "sensor_raw": sensor,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,  # 1 or TDI lines
        "res_text": res_text,
        "pixel_um": pixel,
        "optical_format": None,
        "shutter": None,
        "color": color,
        "color_zh": (
            "黑白"
            if color == "Mono"
            else ("彩色" if color == "Color" else (str(color_cn) if color_cn else None))
        ),
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": map_interface(str(iface) if iface else None),
        "lens_mount": None,
        "product_trends": rec.get("productTrends"),
        "url": f"{BASE}/cn/machinevision/productdetail/?id={pid}" if pid else None,
        "docs_url": None,
        "source": f"hikrobotics.com VisionProductContent secondary={secondary_id}",
        "status": "list_only",
        "scraped_at": scraped_at,
        "remark": None,
        "module_id": secondary_id,
    }


def apply_detail(row: dict[str, Any], detail: dict[str, str]) -> None:
    if not detail:
        return
    if detail.get("型号") and not row.get("model"):
        row["model"] = detail["型号"]
    if detail.get("名称"):
        row["product_name"] = detail["名称"]
    if detail.get("传感器型号"):
        sn = detail["传感器型号"].strip()
        m = re.match(
            r"^(Sony|Gpixel|onsemi|OnSemi|ams|CMOSIS|Teledyne|e2v)\s+(.+)$",
            sn,
            re.I,
        )
        if m:
            row["chip_vendor_guess"] = m.group(1)
            row["sensor"] = m.group(2).strip()
            row["sensor_raw"] = sn
        else:
            row["sensor"] = sn
            row["sensor_raw"] = sn
            row["chip_vendor_guess"] = guess_sensor_vendor(sn)
    if detail.get("分辨率"):
        w, h, t = parse_resolution_hv(detail["分辨率"].replace("×", "x").replace(" ", ""))
        if w:
            row["res_w"], row["res_h"], row["res_text"] = w, h, t
    if detail.get("像元尺寸"):
        row["pixel_um"] = parse_pixel_line(detail["像元尺寸"])
    if detail.get("靶面尺寸"):
        row["optical_format"] = detail["靶面尺寸"].replace("”", '"').replace("″", '"')
    # line rate
    rate = detail.get("最大行频") or detail.get("行频")
    if rate:
        khz, text = parse_line_rate(rate)
        row["line_rate_khz"] = khz if khz is not None else row.get("line_rate_khz")
        row["line_rate_text"] = text or rate
    if detail.get("数据接口"):
        row["interface"] = map_interface(detail["数据接口"]) or row.get("interface")
    if detail.get("黑白/彩色"):
        c = color_from_cn(detail["黑白/彩色"])
        if c:
            row["color"] = c
            row["color_zh"] = (
                "黑白" if c == "Mono" else ("彩色" if c == "Color" else detail["黑白/彩色"])
            )
    if detail.get("镜头接口"):
        row["lens_mount"] = normalize_hik_lens(detail["镜头接口"])
    sh = shutter_from_sensor_type(detail.get("传感器类型"))
    if sh:
        row["shutter"] = sh
    # CIS extras
    extra = []
    for k in ("视野宽度", "精度", "工作距离", "成像模式", "传输模式"):
        if detail.get(k):
            extra.append(f"{k}={detail[k]}")
    if extra:
        prev = row.get("remark")
        row["remark"] = (prev + "; " if prev else "") + "; ".join(extra)
    row["status"] = "list+detail"
    row["source"] = "hikrobotics.com/VisionProductContent+Config"


def fetch_series(
    secondary_id: int,
    size: int,
    max_pages: int | None,
    sleep_s: float,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    series_name = LINE_SERIES.get(secondary_id, str(secondary_id))
    first = parse_list_page(secondary_id, 1, size)
    if first.get("status") != "success":
        raise RuntimeError(f"list failed id={secondary_id}: {first}")
    data = first["data"]
    content = data["VisionProductContent"]
    total = content.get("total") or 0
    pages = content.get("pages") or 1
    if max_pages is not None:
        pages = min(pages, max_pages)
    display = sorted(data.get("VisionConfigDisplay") or [], key=lambda x: x.get("sort") or 0)
    display_names = [d["name"] for d in display]
    print(
        f"[list] id={secondary_id} ({series_name}) total={total} pages={pages} cols={display_names}",
        flush=True,
    )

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
            rows.append(
                map_row(rec, cfg, display_names, series_name, scraped_at, secondary_id)
            )
        print(f"  page {page_no}/{pages} +{len(records)} cum={len(rows)}", flush=True)

    consume(1, first)
    for page in range(2, pages + 1):
        time.sleep(sleep_s)
        payload = parse_list_page(secondary_id, page, size)
        consume(page, payload)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for sid, sname in LINE_SERIES.items():
        paths = sorted(RAW_DIR.glob(f"list_{sid}_p*.json"))
        if not paths:
            print(f"[cache] no files for {sid}", flush=True)
            continue
        for p in paths:
            payload = json.loads(p.read_text(encoding="utf-8"))
            d = payload.get("data") or {}
            display = sorted(
                d.get("VisionConfigDisplay") or [], key=lambda x: x.get("sort") or 0
            )
            display_names = [x["name"] for x in display]
            records = (d.get("VisionProductContent") or {}).get("records") or []
            configs = d.get("VisionProductConfig") or []
            for i, rec in enumerate(records):
                cfg = configs[i] if i < len(configs) else None
                rows.append(map_row(rec, cfg, display_names, sname, scraped_at, sid))
        print(f"[cache] id={sid} pages={len(paths)} rows so far {len(rows)}", flush=True)
    return rows


def enrich_details(rows: list[dict[str, Any]], sleep_s: float, max_detail: int | None) -> None:
    n = len(rows) if max_detail is None else min(max_detail, len(rows))
    print(f"[detail] fetching config for {n} products…", flush=True)
    for i in range(n):
        r = rows[i]
        pid = r.get("product_id")
        if not pid:
            continue
        try:
            detail = parse_detail(int(pid))
            # cache detail
            (RAW_DIR / f"detail_{pid}.json").write_text(
                json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            apply_detail(r, detail)
        except Exception as e:
            r["status"] = f"detail_err:{type(e).__name__}"
        if (i + 1) % 15 == 0 or i + 1 == n:
            print(f"[detail] {i + 1}/{n}", flush=True)
        time.sleep(sleep_s)


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "")).upper()
        if not key:
            continue
        # skip bundle/kit packages for CIS
        name = r.get("product_name") or ""
        if "套包" in name or "套装" in name:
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
                    "line_rate_khz",
                    "interface",
                    "pixel_um",
                    "color",
                    "sensor",
                )
                if x.get(f) not in (None, "")
            )

        if score(r) >= score(prev):
            for k, v in prev.items():
                if r.get(k) in (None, "") and v not in (None, ""):
                    r[k] = v
            best[key] = r
        else:
            for k, v in r.items():
                if prev.get(k) in (None, "") and v not in (None, ""):
                    prev[k] = v
    print(f"[dedupe] {len(rows)} → {len(best)}", flush=True)
    return sorted(best.values(), key=lambda x: (x.get("series") or "", x.get("model") or ""))


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "hikrobot_linescan_cameras.json"
    cpath = CLEAN_DIR / "hikrobot_linescan_cameras.csv"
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

    (RAW_DIR / "linescan_import_meta.json").write_text(
        json.dumps(
            {
                "brand": "Hikrobot",
                "brand_zh": "海康机器人",
                "category": "line-scan",
                "count": len(rows),
                "modules": LINE_SERIES,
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
            write_chips(build_index(with_s), prefix="hikrobot_linescan_sensors")
        else:
            print("[chip] no sensor PN — skip", flush=True)
    except Exception as e:
        print("[chip]", e, flush=True)

    write_xlsx(rows)


def write_xlsx(rows: list[dict[str, Any]]) -> None:
    cols = [
        ("model", "型号"),
        ("brand", "品牌"),
        ("series", "系列"),
        ("category", "分类"),
        ("scan_type", "扫描类型"),
        ("product_name", "产品名称"),
        ("sensor", "传感器"),
        ("res_w", "水平分辨率"),
        ("res_h", "垂直(线/TDI)"),
        ("res_text", "分辨率"),
        ("pixel_um", "像元_um"),
        ("line_rate_khz", "行频_kHz"),
        ("line_rate_text", "行频原文"),
        ("optical_format", "光学尺寸"),
        ("shutter", "曝光模式"),
        ("color", "颜色"),
        ("color_zh", "彩色黑白"),
        ("interface", "接口"),
        ("lens_mount", "镜头接口"),
        ("product_trends", "产品状态"),
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "海康线阵"
    hf = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="922B21")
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
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(len(rows), 1) + 1}"
    ws.freeze_panes = "A2"
    for c in range(1, len(cols) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["F"].width = 36

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "海康机器人 — 工业线阵 / CIS（CL 系列 + CIS）"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = "数据来源: hikrobotics.com VisionProductContent id=45(CL)+377(CIS)"
    ws2["A9"] = "面阵请用 scrapers.brands.hikrobot.adapter（hikrobot_cameras.*）"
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

    out1 = CLEAN_DIR / "hikrobot_linescan_cameras.xlsx"
    out2 = DESKTOP / "海康_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "海康_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Hikrobot line-scan / CIS adapter")
    ap.add_argument("--size", type=int, default=50)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--skip-detail", action="store_true")
    ap.add_argument("--max-detail", type=int, default=None)
    ap.add_argument("--list-sleep", type=float, default=0.35)
    ap.add_argument("--detail-sleep", type=float, default=0.25)
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument(
        "--cl-only",
        action="store_true",
        help="only CL series (id=45), skip CIS",
    )
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        series_ids = [45] if args.cl_only else list(LINE_SERIES.keys())
        rows = []
        for sid in series_ids:
            part = fetch_series(sid, args.size, args.max_pages, args.list_sleep)
            rows.extend(part)
            time.sleep(args.list_sleep)

    if not args.skip_detail and not args.from_cache:
        enrich_details(rows, args.detail_sleep, args.max_detail)
    elif args.from_cache and not args.skip_detail:
        # re-fetch details even from cache list for line rates
        enrich_details(rows, args.detail_sleep, args.max_detail)

    write_outputs(rows)
    clean = json.loads(
        (CLEAN_DIR / "hikrobot_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))}",
        flush=True,
    )
    if clean:
        s = clean[0]
        print(
            f"[sample] {s.get('model')} res={s.get('res_text')} "
            f"kHz={s.get('line_rate_khz')} iface={s.get('interface')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
