"""
MindVision (迈德威视) line-scan camera adapter.

WordPress categories:
  25  线阵工业相机 (+ subcats 58/59/60/131/133)
  129 红外线扫相机

List via wp-json; specs via product page HTML (table or div.item).

Usage:
  python -m scrapers.brands.mindvision.adapter_linescan
  python -m scrapers.brands.mindvision.adapter_linescan --from-cache
  python -m scrapers.brands.mindvision.adapter_linescan --max-posts 5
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
    parse_pixel_um,
    parse_resolution_hv,
)
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402
from scrapers.brands.mindvision.adapter import (  # noqa: E402
    color_from,
    normalize_lens,
    parse_pairs_from_html,
    pick,
    series_from_model,
    shutter_from,
)

BASE = "https://www.mindvision.com.cn"
LIST_URL = f"{BASE}/wp-json/wp/v2/posts"
# main + IR + subcats (overlap OK; dedupe by post id)
LINE_CATS = [25, 129, 58, 59, 60, 131, 133]

RAW_DIR = _ROOT / "storage" / "raw" / "mindvision"
CLEAN_DIR = _ROOT / "storage" / "clean"
DESKTOP = Path(r"C:\Users\22082\Desktop")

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
            print(f"  retry {i + 1}/{tries} {type(e).__name__}", flush=True)
            time.sleep(2 + i * 1.5)
    raise RuntimeError(f"GET failed {url}: {last}")


def parse_div_items(html: str) -> dict[str, str]:
    """Parse div.item blocks: <p>key</p> value…"""
    soup = BeautifulSoup(html, "html.parser")
    pairs: dict[str, str] = {}
    for it in soup.select("div.item"):
        ps = it.find_all("p")
        if not ps:
            continue
        key = ps[0].get_text(" ", strip=True)
        key = key.replace("：", "").replace(":", "").replace(" ", "").strip()
        # value = rest of text after first p
        full = it.get_text(" ", strip=True)
        val = full
        if full.startswith(ps[0].get_text(" ", strip=True)):
            val = full[len(ps[0].get_text(" ", strip=True)) :].strip()
        # fallback multi-p
        if not val and len(ps) > 1:
            val = " ".join(p.get_text(" ", strip=True) for p in ps[1:])
        if key and val and len(key) < 40:
            pairs[key] = val
    return pairs


def parse_pairs(html: str) -> dict[str, str]:
    table = parse_pairs_from_html(html)
    divs = parse_div_items(html)
    # merge: prefer more complete set
    if not table:
        return divs
    if not divs:
        return table
    out = dict(table)
    for k, v in divs.items():
        if k not in out or (len(v) > len(out.get(k) or "")):
            out[k] = v
    return out


def map_interface(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    low = s.lower().replace(" ", "")
    if "pcie" in low or "pcle" in low:
        return "PCIe"
    if "cxp" in low or "coax" in low:
        if "12" in low:
            return "CXP12"
        if "6" in low:
            return "CXP6"
        return "CXP"
    if "万兆" in s or "10g" in low:
        return "10GigE"
    if "2.5" in low:
        return "2.5GigE"
    if "千兆" in s or "gige" in low:
        return "GigE"
    if "usb3" in low or "usb 3" in low:
        return "USB3"
    if "usb2" in low:
        return "USB2"
    if "光口" in s or "fiber" in low or "qsfp" in low:
        return "Fiber"
    if "camera link" in low or low in {"cl"}:
        return "CL"
    return s[:40]


def parse_line_rate(raw: str | None) -> tuple[float | None, str | None]:
    if not raw:
        return None, None
    s = str(raw).strip()
    if not s:
        return None, None
    # prefer numbers with K/kHz
    nums = re.findall(r"([\d.]+)\s*[kK]", s)
    vals: list[float] = []
    for n in nums:
        try:
            vals.append(float(n))
        except ValueError:
            pass
    if vals:
        # use max mentioned (often 狂暴 mode higher)
        return max(vals), s[:200]
    m = re.search(r"([\d.]+)\s*(k\s*hz|khz|hz)?", s, re.I)
    if m:
        try:
            val = float(m.group(1))
            unit = (m.group(2) or "khz").lower().replace(" ", "")
            if unit == "hz" and val >= 1000:
                val = val / 1000.0
            return val, s[:200]
        except ValueError:
            pass
    return None, s[:200]


def parse_pixel_line(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).replace("×", "x").replace("*", "x").replace("um", "μm")
    m = re.search(r"([\d.]+)\s*(?:μm|um)?\s*x", s, re.I)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return parse_pixel_um(raw)


def category_from_res(res_w: int | None, res_h: int | None, model: str, res_text: str | None) -> str:
    blob = f"{res_text or ''} {model or ''}".upper()
    if res_h and res_h > 1:
        # multi-line / TDI
        if res_w and res_w >= 12000:
            return "TDI-16K"
        if res_w and res_w >= 6000:
            return "TDI-8K"
        if res_w and res_w >= 3000:
            return "TDI-4K"
        if res_w and res_w >= 1000:
            return "TDI-2K"
        return "TDI"
    if re.search(r"16K|16384", blob) or (res_w and res_w >= 12000):
        return "16K"
    if re.search(r"8K|8192", blob) or (res_w and res_w >= 6000):
        return "8K"
    if re.search(r"4K|4096", blob) or (res_w and res_w >= 3000):
        return "4K"
    if re.search(r"2K|2048", blob) or (res_w and res_w >= 1000):
        return "2K"
    return "线阵"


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
        model = m.group(1) if m else title.replace("工业相机", "").replace("线阵", "").strip()

    res_raw = pick(pairs, "有效像素", "分辨率")
    res_w = res_h = res_text = None
    if res_raw:
        res_w, res_h, res_text = parse_resolution_hv(
            res_raw.replace("×", "x").replace("X", "x").replace("*", "x")
        )
        if res_w and res_h:
            # allow tall TDI (e.g. 8192x256) but reject area-like junk
            if res_w > 30000 or res_h > 2000:
                if res_h > 2000 and res_w > 2000:
                    res_w = res_h = res_text = None

    pixel = pick(pairs, "像元尺寸", "像元")
    optical = pick(pairs, "光学尺寸", "靶面")
    if optical:
        optical = optical.replace("″", '"').replace("”", '"')

    # avoid bare "接口" — it also matches 镜头接口
    iface = None
    for k, v in pairs.items():
        if "镜头" in k:
            continue
        if any(t in k for t in ("数据接口", "传输接口", "网络接口", "通讯接口")):
            iface = v
            break
    if not iface:
        for k, v in pairs.items():
            if k in {"接口", "数据接口", "传输接口"} or (
                "接口" in k and "镜头" not in k and "电源" not in k and "I/O" not in k
            ):
                iface = v
                break
    iface_n = map_interface(iface)
    # if still looks like a mount, clear
    if iface_n and re.search(r"M\d+|法兰|mount|镜头", str(iface_n), re.I):
        iface_n = None

    rate_raw = pick(pairs, "最大行频", "行频", "视频输出格式")
    # also scan any key containing 行频
    if not rate_raw:
        for k, v in pairs.items():
            if "行频" in k:
                rate_raw = v
                break
    line_rate_khz, line_rate_text = parse_line_rate(rate_raw)

    color, color_zh = color_from(model, pairs)
    # div key 黑白/彩色
    cm = pick(pairs, "黑白/彩色", "颜色")
    if cm:
        if "黑白" in cm or "Mono" in cm:
            color, color_zh = "Mono", "黑白"
        elif "彩色" in cm or "Color" in cm:
            color, color_zh = "Color", "彩色"
        elif "红外" in cm or "NIR" in cm.upper() or "SWIR" in cm.upper():
            color, color_zh = ("SWIR" if "SWIR" in cm.upper() or "短波" in cm else "NIR"), cm

    shutter = shutter_from(pairs)
    if not shutter:
        exp = pick(pairs, "曝光方式", "快门")
        if exp:
            if "全局" in exp or "Global" in exp:
                shutter = "Global"
            elif "卷帘" in exp or "Rolling" in exp:
                shutter = "Rolling"

    sensor_raw = pick(pairs, "传感器型号", "感光芯片", "芯片") or pick(pairs, "传感器类型", "传感器")
    sensor = None
    if sensor_raw and re.search(
        r"IMX|PYTHON|GMAX|AR0|SC\d|XGS|CMV|MT9|NOIP", sensor_raw, re.I
    ):
        m = re.search(
            r"(IMX\w+|PYTHON[\w-]*|GMAX\w+|AR0\w+|SC\d\w*|XGS\w+|CMV\w+|MT9\w+)",
            sensor_raw,
            re.I,
        )
        sensor = m.group(1) if m else None

    lens = normalize_lens(pick(pairs, "镜头接口", "镜头座"))
    series = series_from_model(model)
    cat = category_from_res(res_w, res_h, model, res_text)
    scan_type = "line-scan"
    if res_h and res_h > 1:
        scan_type = "TDI" if res_h >= 32 else "multi-line"
    if "红外" in title or "SWIR" in title.upper() or color in {"NIR", "SWIR"}:
        if color in (None, "Mono"):
            # keep if IR product
            pass
        if "红外" in title or re.search(r"I$|[-_]I", model, re.I):
            scan_type = "IR-line"

    return {
        "model": model.strip(),
        "brand": "迈德威视",
        "brand_en": "MindVision",
        "series": series,
        "category": cat,
        "scan_type": scan_type,
        "product_name": title,
        "sensor": sensor,
        "sensor_raw": sensor_raw,
        "chip_vendor_guess": guess_sensor_vendor(sensor) if sensor else None,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": res_text or (res_raw if res_raw else None),
        "pixel_um": parse_pixel_line(pixel),
        "optical_format": optical,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": iface_n,
        "lens_mount": lens,
        "url": post.get("link"),
        "post_id": post.get("id"),
        "source": "mindvision.com.cn/wp-json+html (line-scan cats)",
        "status": "html_parsed" if pairs else "title_only",
        "scraped_at": scraped_at,
        "remark": None if pairs else "页面未解析到参数",
    }


def list_category(cat_id: int, per_page: int = 50) -> list[dict[str, Any]]:
    posts: list[dict] = []
    page = 1
    while page <= 20:
        url = (
            f"{LIST_URL}?categories={cat_id}&per_page={per_page}&page={page}"
            f"&_fields=id,link,title,categories"
        )
        r = http_get(url)
        batch = r.json()
        if not isinstance(batch, list) or not batch:
            break
        posts.extend(batch)
        total_pages = int(r.headers.get("X-WP-TotalPages") or 1)
        print(
            f"  cat={cat_id} page={page}/{total_pages} +{len(batch)}",
            flush=True,
        )
        if page >= total_pages:
            break
        page += 1
        time.sleep(0.4)
    return posts


def collect_posts() -> list[dict[str, Any]]:
    seen: dict[int, dict] = {}
    for cid in LINE_CATS:
        try:
            batch = list_category(cid)
        except Exception as e:
            print(f"[list] cat {cid} FAIL {e}", flush=True)
            continue
        for p in batch:
            pid = p.get("id")
            if pid is not None and pid not in seen:
                seen[pid] = p
        time.sleep(0.3)
    posts = list(seen.values())
    print(f"[list] unique posts={len(posts)}", flush=True)
    return posts


def fetch_all(
    sleep_s: float = 0.8,
    max_posts: int | None = None,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    scraped_at = date.today().isoformat()
    posts = collect_posts()
    if max_posts is not None:
        posts = posts[:max_posts]
    (RAW_DIR / "line_post_index.json").write_text(
        json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    rows: list[dict[str, Any]] = []
    for i, post in enumerate(posts, 1):
        link = post.get("link") or f"{BASE}/archives/{post.get('id')}"
        pairs: dict[str, str] = {}
        try:
            page = http_get(link, tries=5, timeout=100)
            (RAW_DIR / f"line_post_{post.get('id')}.html").write_text(
                page.text, encoding="utf-8", errors="ignore"
            )
            pairs = parse_pairs(page.text)
        except Exception as e:
            print(f"  detail fail {post.get('id')}: {e}", flush=True)
        rows.append(map_product(post, pairs, scraped_at))
        if i % 5 == 0 or i == len(posts):
            print(
                f"[detail] {i}/{len(posts)} "
                f"res={sum(1 for r in rows if r.get('res_w'))} "
                f"rate={sum(1 for r in rows if r.get('line_rate_khz') is not None)} "
                f"ok={sum(1 for r in rows if r.get('status') == 'html_parsed')}",
                flush=True,
            )
        time.sleep(sleep_s)
    return rows


def load_from_cache() -> list[dict[str, Any]]:
    scraped_at = date.today().isoformat()
    idx_path = RAW_DIR / "line_post_index.json"
    if not idx_path.exists():
        raise FileNotFoundError("line_post_index.json missing — run full scrape first")
    posts = json.loads(idx_path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for post in posts:
        pid = post.get("id")
        html_path = RAW_DIR / f"line_post_{pid}.html"
        pairs: dict[str, str] = {}
        if html_path.exists():
            pairs = parse_pairs(html_path.read_text(encoding="utf-8", errors="ignore"))
        rows.append(map_product(post, pairs, scraped_at))
    print(f"[cache] posts={len(posts)} rows={len(rows)}", flush=True)
    return rows


def dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = re.sub(r"\s+", "", (r.get("model") or "")).upper()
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
                    "line_rate_khz",
                    "interface",
                    "pixel_um",
                    "color",
                    "sensor",
                    "lens_mount",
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
    return sorted(
        best.values(),
        key=lambda x: (x.get("series") or "", x.get("model") or ""),
    )


def write_outputs(rows: list[dict[str, Any]]) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    rows = dedupe(rows)
    jpath = CLEAN_DIR / "mindvision_linescan_cameras.json"
    cpath = CLEAN_DIR / "mindvision_linescan_cameras.csv"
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
                "brand": "迈德威视",
                "brand_en": "MindVision",
                "category": "line-scan",
                "count": len(rows),
                "cats": LINE_CATS,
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
            write_chips(build_index(with_s), prefix="mindvision_linescan_sensors")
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
        ("sensor_raw", "传感器原文"),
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
        ("url", "产品页"),
        ("status", "数据状态"),
        ("source", "来源"),
        ("scraped_at", "抓取日期"),
        ("remark", "备注"),
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "迈德威视线阵"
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
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["F"].width = 36

    ws2 = wb.create_sheet("汇总")
    ws2["A1"] = "迈德威视 MindVision — 工业线阵 / TDI / 红外线扫"
    ws2["A1"].font = Font(bold=True, size=13)
    ws2["A2"] = f"机型数量(去重): {len(rows)}"
    ws2["A3"] = f"有水平分辨率: {sum(1 for r in rows if r.get('res_w'))}"
    ws2["A4"] = f"有行频: {sum(1 for r in rows if r.get('line_rate_khz') is not None)}"
    ws2["A5"] = f"有颜色: {sum(1 for r in rows if r.get('color'))}"
    ws2["A6"] = f"有接口: {sum(1 for r in rows if r.get('interface'))}"
    ws2["A7"] = f"有像元: {sum(1 for r in rows if r.get('pixel_um'))}"
    ws2["A8"] = "数据来源: mindvision.com.cn 线阵分类 25/58/59/60/131/133 + 红外线扫 129"
    ws2["A9"] = "面阵请用 scrapers.brands.mindvision.adapter (cat=24)"
    ws2["A11"] = "系列分布"
    for i, (k, v) in enumerate(Counter(r.get("series") for r in rows).most_common(), 12):
        ws2[f"A{i}"] = k
        ws2[f"B{i}"] = v
    ws2["D11"] = "分类"
    for i, (k, v) in enumerate(Counter(r.get("category") for r in rows).most_common(), 12):
        ws2[f"D{i}"] = k
        ws2[f"E{i}"] = v
    ws2["G11"] = "接口"
    for i, (k, v) in enumerate(Counter(r.get("interface") for r in rows).most_common(), 12):
        ws2[f"G{i}"] = k
        ws2[f"H{i}"] = v
    ws2["J11"] = "颜色"
    for i, (k, v) in enumerate(Counter(r.get("color") for r in rows).most_common(), 12):
        ws2[f"J{i}"] = k
        ws2[f"K{i}"] = v

    out1 = CLEAN_DIR / "mindvision_linescan_cameras.xlsx"
    out2 = DESKTOP / "迈德威视_线阵相机列表.xlsx"
    wb.save(out1)
    try:
        wb.save(out2)
        print(f"[out] {out2}", flush=True)
    except PermissionError:
        alt = DESKTOP / "迈德威视_线阵相机列表_新.xlsx"
        wb.save(alt)
        print(f"[out] {alt}", flush=True)
    print(f"[out] {out1}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="MindVision line-scan adapter")
    ap.add_argument("--from-cache", action="store_true")
    ap.add_argument("--max-posts", type=int, default=None)
    ap.add_argument("--sleep", type=float, default=0.8)
    args = ap.parse_args()

    if args.from_cache:
        rows = load_from_cache()
    else:
        rows = fetch_all(sleep_s=args.sleep, max_posts=args.max_posts)
    write_outputs(rows)

    clean = json.loads(
        (CLEAN_DIR / "mindvision_linescan_cameras.json").read_text(encoding="utf-8")
    )
    print("[summary] series", Counter(r.get("series") for r in clean).most_common())
    print("[summary] category", Counter(r.get("category") for r in clean).most_common())
    print("[summary] scan_type", Counter(r.get("scan_type") for r in clean).most_common())
    print("[summary] interface", Counter(r.get("interface") for r in clean).most_common())
    print("[summary] color", Counter(r.get("color") for r in clean).most_common())
    print(
        f"[summary] n={len(clean)} "
        f"res={sum(1 for r in clean if r.get('res_w'))} "
        f"line_rate={sum(1 for r in clean if r.get('line_rate_khz') is not None)} "
        f"pixel={sum(1 for r in clean if r.get('pixel_um'))} "
        f"color={sum(1 for r in clean if r.get('color'))} "
        f"iface={sum(1 for r in clean if r.get('interface'))} "
        f"lens={sum(1 for r in clean if r.get('lens_mount'))}",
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
