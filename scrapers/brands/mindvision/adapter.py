"""
MindVision (迈德威视) area-scan camera adapter.

WordPress category 24 = 常规面阵工业相机 (~296 posts).
List via wp-json, specs via product page HTML tables.

Usage:
  python -m scrapers.brands.mindvision.adapter
  python -m scrapers.brands.mindvision.adapter --max-pages 2 --per-page 10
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
from bs4 import BeautifulSoup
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

BASE = "https://www.mindvision.com.cn"
LIST_URL = f"{BASE}/wp-json/wp/v2/posts"
AREA_CAT = 24  # 常规面阵工业相机

RAW_DIR = _ROOT / "storage" / "raw" / "mindvision"
CLEAN_DIR = _ROOT / "storage" / "clean"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)


def http_get(url: str, tries: int = 6, timeout: int = 120) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            print(f"  retry {i+1}/{tries} {type(e).__name__}", flush=True)
            time.sleep(2 + i * 1.5)
    raise RuntimeError(f"GET failed {url}: {last}")


def parse_pairs_from_html(html: str) -> dict[str, str]:
    """Parse product specs from tables AND div.item elements."""
    soup = BeautifulSoup(html, "html.parser")
    pairs: dict[str, str] = {}

    # --- 1. Parse <table> elements (traditional product-parameter tables) ---
    best_table: dict[str, str] = {}
    for table in soup.select("table"):
        tp: dict[str, str] = {}
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if len(cells) < 2:
                continue
            k = cells[0].replace("：", ":").replace(":", "").strip()
            v = cells[1].strip()
            if not k or not v or len(k) > 40:
                continue
            tp[k] = v
        keys = " ".join(tp.keys())
        score = 0
        for token in ("型号", "分辨率", "像元", "传输接口", "光学尺寸", "传感器"):
            if token in keys:
                score += 1
        if score >= 3 and (
            not best_table
            or score
            > sum(
                1
                for t in ("型号", "分辨率", "像元", "传输接口", "光学尺寸", "传感器")
                if t in " ".join(best_table.keys())
            )
        ):
            best_table = tp
        if score >= 4 and "型号" in keys:
            pairs.update(tp)  # good table found, merge immediately
            break
    pairs.update(best_table)

    # --- 2. Parse div.item elements (e.g. <div class="item"><p>key</p><p>val</p></div>) ---
    for item in soup.select("div.item"):
        # Find child elements that contain text (p, span, label, etc.)
        children = [
            c
            for c in item.find_all(["p", "span", "label", "div", "dt", "dd"])
            if c.get_text(strip=True)
        ]
        if len(children) >= 2:
            k = children[0].get_text(" ", strip=True).replace("：", ":").replace(":", "").strip()
            v = children[1].get_text(" ", strip=True).strip()
            if k and v and len(k) < 40:
                pairs[k] = v

    return pairs


def pick(pairs: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        for pk, pv in pairs.items():
            if k in pk:
                return pv
    return None


def color_from(model: str, pairs: dict[str, str]) -> tuple[str | None, str | None]:
    for k, v in pairs.items():
        if "黑白" in k or "彩色" in k or "颜色" in k or "Mono" in k:
            if "黑白" in v or "Mono" in v or "mono" in v:
                return "Mono", "黑白"
            if "彩色" in v or "Color" in v or "color" in v:
                return "Color", "彩色"
    m = (model or "").upper()
    # MV-SUC2500GM / GC, MV-UB134GM, MV-UH840C
    if re.search(r"G?M(?:-|$)", m) and not re.search(r"G?C(?:-|$)", m):
        # ends with M or GM
        if m.endswith("M") or re.search(r"GM(?:-|$)", m) or re.search(r"[^C]M(?:-|$)", m):
            if m.endswith("C") or re.search(r"GC(?:-|$)", m) or m.endswith("C工业"):
                pass
    if re.search(r"(GM|UM|TM|XM|BM)(?:-|$)", m) or (
        m.endswith("M") and not m.endswith("CM")
    ):
        return "Mono", "黑白"
    if re.search(r"(GC|UC|TC|XC|BC)(?:-|$)", m) or m.endswith("C"):
        return "Color", "彩色"
    return None, None


def shutter_from(pairs: dict[str, str]) -> str | None:
    for k, v in pairs.items():
        if "快门" in k or "曝光" in k or "shutter" in k.lower():
            if "全局" in v or "Global" in v:
                return "Global"
            if "卷帘" in v or "Rolling" in v:
                return "Rolling"
    # sensor field sometimes "CMOS 全局快门"
    sens = pick(pairs, "传感器", "Sensor") or ""
    if "全局" in sens:
        return "Global"
    if "卷帘" in sens:
        return "Rolling"
    return None


def series_from_model(model: str) -> str:
    m = (model or "").upper()
    # MV-SUC / MV-GE / MV-UB / MV-UH / MV-MS / MV-H2F / MV-PX ...
    m2 = re.match(r"MV-([A-Z0-9]+)", m)
    if not m2:
        return "MindVision"
    token = m2.group(1)
    # take letter prefix before digits
    pref = re.match(r"([A-Z]+)", token)
    return pref.group(1) if pref else token[:4]


def normalize_lens(v: str | None) -> str | None:
    if not v:
        return "C-mount"
    if re.search(r"c口|c接口|c-mount|c mount|^c$", v, re.I):
        return "C-mount"
    if re.search(r"cs口|cs接口|cs-mount|\bcs\b", v, re.I):
        return "CS-mount"
    if re.search(r"m12|s口|s-mount", v, re.I):
        return "S-mount"
    if re.search(r"m58", v, re.I):
        return "M58"
    if re.search(r"m72", v, re.I):
        return "M72"
    return v[:40]


def parse_res_fps_combo(text: str | None) -> tuple[int | None, int | None, str | None, float | None]:
    """Parse MindVision combined field values like '1920x1080最大@60FPS' / '2592x2160 MAX@120.75FPS'.

    Returns (res_w, res_h, res_text, fps).
    """
    if not text:
        return None, None, None, None
    s = str(text).strip()
    res_w = res_h = res_text = None
    fps = None
    m = re.search(
        r"(\d+)\s*[xX×*]\s*(\d+)\s*(?:最大|MAX)?\s*@\s*([\d.]+)\s*(?:FPS|fps|帧)?",
        s,
    )
    if m:
        res_w, res_h = int(m.group(1)), int(m.group(2))
        res_text = f"{res_w}x{res_h}"
        try:
            fps = float(m.group(3))
        except ValueError:
            fps = None
        return res_w, res_h, res_text, fps
    # resolution only
    m = re.search(r"(\d+)\s*[xX×*]\s*(\d+)", s)
    if m:
        res_w, res_h = int(m.group(1)), int(m.group(2))
        res_text = f"{res_w}x{res_h}"
    # fps only
    m = re.search(r"@\s*([\d.]+)\s*(?:FPS|fps)?", s, re.I)
    if not m:
        m = re.search(r"([\d.]+)\s*(?:FPS|fps)", s, re.I)
    if m:
        try:
            fps = float(m.group(1))
        except ValueError:
            fps = None
    return res_w, res_h, res_text, fps


def map_product(
    post: dict[str, Any],
    pairs: dict[str, str],
    scraped_at: str,
) -> dict[str, Any]:
    title = (post.get("title") or {}).get("rendered") or ""
    title = re.sub(r"<[^>]+>", "", title)
    model = pick(pairs, "型号") or ""
    if not model:
        m = re.search(r"(MV-[A-Z0-9\-]+)", title, re.I)
        model = m.group(1) if m else title.replace("工业相机", "").strip()

    res_raw = pick(pairs, "分辨率")
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(
            res_raw.replace("×", "x").replace("X", "x").replace("*", "x")
        )
        # sanity: reject garbage like 23840x2160 from mixed page content
        if res_w and res_h:
            mp_est = res_w * res_h / 1e6
            if res_w > 20000 or res_h > 20000 or mp_est > 250 or res_w < 100:
                res_w = res_h = res_text = None

    # MindVision pages put both in one field: 分辨率@帧率 → "1920x1080最大@60FPS"
    combo = pick(pairs, "分辨率@帧率", "分辨率@帧", "分辨率帧率") or ""
    if not combo:
        # any key containing both 分辨率 and 帧率
        for k, v in pairs.items():
            if "分辨率" in k and "帧" in k:
                combo = v
                break
    c_w, c_h, c_text, c_fps = parse_res_fps_combo(combo)
    if c_w and c_h and (not res_w or not res_h):
        res_w, res_h, res_text = c_w, c_h, c_text
    elif c_w and c_h and res_w and res_h:
        # prefer combo if dedicated 分辨率 was garbage / missing text
        if not res_text:
            res_text = c_text

    pixel = pick(pairs, "像元")
    optical = pick(pairs, "光学尺寸", "靶面")
    if optical:
        optical = optical.replace("″", '"').replace("”", '"').replace("''", '"')

    iface = pick(pairs, "传输接口", "数据接口", "接口")
    if iface:
        iface_n = normalize_interface(iface.split()[0]) or iface
        # Chinese names
        low = iface.lower()
        if "万兆" in iface or "10g" in low:
            iface_n = "10GigE"
        elif "千兆" in iface or "gige" in low:
            iface_n = "GigE"
        elif "usb3" in low or "usb 3" in low:
            iface_n = "USB3"
        elif "usb2" in low:
            iface_n = "USB2"
        elif "cxp" in low or "coax" in low:
            iface_n = "CXP"
        elif "光口" in iface:
            iface_n = "Fiber"
    else:
        iface_n = None

    # fps: prefer combo @xxFPS (pick('帧率') wrongly matches key 分辨率@帧率 → first num is width)
    fps = c_fps
    if fps is None:
        for k, v in pairs.items():
            if "分辨率" in k:
                continue
            if k in ("帧率", "最大帧率", "最高帧率") or (
                "帧率" in k and "分辨率" not in k
            ):
                # if value still looks like res@fps combo
                _, _, _, f2 = parse_res_fps_combo(v)
                fps = f2 if f2 is not None else parse_fps(v)
                if fps is not None:
                    break
    color, color_zh = color_from(model, pairs)
    shutter = shutter_from(pairs)

    sensor_raw = pick(pairs, "传感器型号", "感光芯片", "芯片") or pick(pairs, "传感器")
    sensor = None
    if sensor_raw and re.search(
        r"IMX|PYTHON|GMAX|AR0|SC\d|XGS|CMV|MT9|NOIP|RJ\d|GSENSE|GSPRINT", sensor_raw, re.I
    ):
        m = re.search(
            r"(IMX\w+|PYTHON[\w-]*|GMAX\w+|AR0\w+|SC\d\w*|XGS\w+|CMV\w+|MT9\w+|NOIP\w+|RJ\w+|GSENSE\w+|GSPRINT\w+)",
            sensor_raw,
            re.I,
        )
        sensor = m.group(1) if m else sensor_raw
    # else leave null (often just "CMOS")

    lens = normalize_lens(pick(pairs, "镜头接口", "镜头座"))

    return {
        "model": model.strip(),
        "brand": "迈德威视",
        "series": series_from_model(model),
        "product_name": title,
        "sensor": sensor,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text,
        "pixel_um": parse_pixel_um(pixel) if pixel else None,
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": round(res_w * res_h / 1e6, 2) if res_w and res_h else None,
        "fps": fps,
        "interface": iface_n,
        "lens_mount": lens,
        "url": post.get("link"),
        "post_id": post.get("id"),
        "source": "mindvision.com.cn/wp-json+html",
        "status": "html_table" if pairs else "title_only",
        "scraped_at": scraped_at,
        "remark": None if pairs else "页面未解析到参数表",
    }


def list_posts(page: int, per_page: int) -> tuple[list[dict], int, int]:
    url = (
        f"{LIST_URL}?categories={AREA_CAT}&per_page={per_page}&page={page}"
        f"&_fields=id,link,title"
    )
    r = http_get(url)
    total = int(r.headers.get("X-WP-Total") or 0)
    pages = int(r.headers.get("X-WP-TotalPages") or 1)
    return r.json(), total, pages


def fetch_all(
    per_page: int = 20,
    max_pages: int | None = None,
    sleep_s: float = 0.8,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    first, total, pages = list_posts(1, per_page)
    if max_pages is not None:
        pages = min(pages, max_pages)
    print(f"[list] category={AREA_CAT} total={total} pages={pages} per_page={per_page}", flush=True)

    # collect all meta first (stable)
    posts: list[dict] = []
    posts.extend(first)
    print(f"[list] page 1/{pages} +{len(first)}", flush=True)
    for page in range(2, pages + 1):
        time.sleep(sleep_s)
        try:
            batch, _, _ = list_posts(page, per_page)
        except Exception as e:
            print(f"[list] page {page} FAIL {e}", flush=True)
            continue
        posts.extend(batch)
        print(f"[list] page {page}/{pages} +{len(batch)} cum={len(posts)}", flush=True)

    (RAW_DIR / "post_index.json").write_text(
        json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    rows: list[dict[str, Any]] = []
    for i, post in enumerate(posts, 1):
        link = post.get("link") or f"{BASE}/archives/{post.get('id')}"
        pairs: dict[str, str] = {}
        try:
            page = http_get(link, tries=5, timeout=100)
            (RAW_DIR / f"post_{post.get('id')}.html").write_text(
                page.text, encoding="utf-8", errors="ignore"
            )
            pairs = parse_pairs_from_html(page.text)
        except Exception as e:
            print(f"  detail fail {post.get('id')}: {e}", flush=True)
        row = map_product(post, pairs, scraped_at)
        rows.append(row)
        if i % 10 == 0 or i == len(posts):
            print(
                f"[detail] {i}/{len(posts)} "
                f"res={sum(1 for r in rows if r.get('res_w'))} "
                f"pairs_ok={sum(1 for r in rows if r.get('status')=='html_table')}",
                flush=True,
            )
        time.sleep(sleep_s)

    return rows


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    deduped = []
    for r in rows:
        m = (r.get("model") or "").upper()
        if not m or m in seen:
            continue
        seen.add(m)
        deduped.append(r)
    rows = deduped

    jpath = CLEAN_DIR / "mindvision_cameras.json"
    cpath = CLEAN_DIR / "mindvision_cameras.csv"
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

    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        write_chips(
            build_index([r for r in rows if r.get("sensor")]),
            prefix="mindvision_sensors",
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
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "迈德威视面阵"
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
    ws.column_dimensions["A"].width = 24

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "迈德威视 MindVision 常规面阵工业相机"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量: {len(rows)}"
    ws2["A3"] = f"有分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有曝光: {sum(1 for r in rows if r.get('shutter'))}"
    ws2["A5"] = f"有彩色黑白: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有传感器PN: {sum(1 for r in rows if r.get('sensor'))}"
    ws2["A8"] = "系列前缀分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(20), 9):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v

    out1 = CLEAN_DIR / "mindvision_cameras.xlsx"
    out2 = Path(r"C:\Users\22082\Desktop") / "迈德威视_面阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = Path(r"C:\Users\22082\Desktop") / "迈德威视_面阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def rebuild_from_cache() -> list[dict[str, Any]]:
    """Re-parse cached product HTML without network (for field parser fixes)."""
    scraped_at = date.today().isoformat()
    index_path = RAW_DIR / "post_index.json"
    posts: list[dict] = []
    if index_path.exists():
        posts = json.loads(index_path.read_text(encoding="utf-8"))
    else:
        # fall back: invent posts from html files
        for hp in sorted(RAW_DIR.glob("post_*.html")):
            m = re.search(r"post_(\d+)\.html", hp.name)
            if not m:
                continue
            pid = int(m.group(1))
            posts.append(
                {
                    "id": pid,
                    "link": f"{BASE}/archives/{pid}",
                    "title": {"rendered": ""},
                }
            )
    rows: list[dict[str, Any]] = []
    for i, post in enumerate(posts, 1):
        pid = post.get("id")
        hp = RAW_DIR / f"post_{pid}.html"
        pairs: dict[str, str] = {}
        if hp.exists():
            pairs = parse_pairs_from_html(
                hp.read_text(encoding="utf-8", errors="ignore")
            )
        row = map_product(post, pairs, scraped_at)
        # if model empty, try from existing clean or title
        if not row.get("model") and post.get("title"):
            t = (post.get("title") or {}).get("rendered") or ""
            t = re.sub(r"<[^>]+>", "", t)
            m = re.search(r"(MV-[\w\-]+)", t, re.I)
            if m:
                row["model"] = m.group(1)
        rows.append(row)
        if i % 50 == 0 or i == len(posts):
            print(
                f"[cache] {i}/{len(posts)} "
                f"fps={sum(1 for r in rows if r.get('fps') is not None)} "
                f"res={sum(1 for r in rows if r.get('res_w'))}",
                flush=True,
            )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-page", type=int, default=20)
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--sleep", type=float, default=0.8)
    ap.add_argument(
        "--from-cache",
        action="store_true",
        help="Re-parse local raw HTML only (no network)",
    )
    args = ap.parse_args()
    if args.from_cache:
        rows = rebuild_from_cache()
    else:
        rows = fetch_all(args.per_page, args.max_pages, args.sleep)
    write_outputs(rows)
    print("[summary] series", Counter(r.get("series") for r in rows).most_common(12))
    print("[summary] color", Counter(r.get("color") for r in rows))
    print(
        f"[summary] n={len(rows)} res={sum(1 for r in rows if r.get('res_w'))} "
        f"fps={sum(1 for r in rows if r.get('fps') is not None)} "
        f"shutter={sum(1 for r in rows if r.get('shutter'))} "
        f"color={sum(1 for r in rows if r.get('color'))} "
        f"sensor={sum(1 for r in rows if r.get('sensor'))}",
        flush=True,
    )


if __name__ == "__main__":
    main()
