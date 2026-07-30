"""
Basler area-scan camera adapter.

V1:
  1) Magento product list API (category_id=185) — full catalog
  2) Optional docs.baslerweb.com enrichment — resolution / pixel / mount

Usage:
  python -m scrapers.brands.basler.adapter
  python -m scrapers.brands.basler.adapter --max-pages 2 --max-enrich 5
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path
from typing import Any

import requests

# Allow running as script: python adapter.py
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.basler_model import parse_basler_color  # noqa: E402
from scrapers.lib.normalize import (  # noqa: E402
    normalize_color,
    normalize_interface,
    normalize_shutter,
    parse_fps,
    parse_mp,
    parse_pixel_um,
    parse_resolution_hv,
)

STORE = "emea_en"
LOCALE = "en"
# Area scan cameras category (verified 2026-07)
DEFAULT_CATEGORY_ID = "185"
LIST_URL = "https://www.baslerweb.com/api/magento/products"
SHOP_URL = "https://www.baslerweb.com/en/shop/{url_key}/"
# docs URLs are lowercase model names (acA2440-75um -> aca2440-75um)
DOCS_URL = "https://docs.baslerweb.com/{model}"

RAW_DIR = _ROOT / "storage" / "raw" / "basler"
CLEAN_DIR = _ROOT / "storage" / "clean"

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json,text/html,*/*",
    }
)


def series_from_model(model: str) -> str:
    m = model.strip()
    rules = [
        (r"^a2A", "ace 2"),
        (r"^acA", "ace"),
        (r"^boA", "boost"),
        (r"^daA", "dart"),
        (r"^dmA", "dart"),
        (r"^puA", "pulse"),
        (r"^meA", "med ace"),
        (r"^r2L", "racer 2"),  # line, if mixed
        (r"^raL", "racer"),
    ]
    for pat, series in rules:
        if re.match(pat, m):
            return series
    return "unknown"


def _attr_map(item: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    block = (item.get("custom_attributesV2") or {}).get("items") or []
    for a in block:
        code = a.get("code")
        if not code:
            continue
        if "selected_options" in a and a["selected_options"]:
            out[code] = a["selected_options"][0].get("label")
        else:
            out[code] = a.get("value")
    return out


def fetch_list_page(category_id: str, page: int) -> dict[str, Any]:
    filters = {
        "sort_dir": ["asc"],
        "page": [str(page)],
        "category_id": [str(category_id)],
    }
    q = urllib.parse.quote(json.dumps(filters, separators=(",", ":")))
    url = f"{LIST_URL}?store={STORE}&locale={LOCALE}&filters={q}"
    r = SESSION.get(url, timeout=60)
    r.raise_for_status()
    return r.json()


def fetch_all_list(
    category_id: str,
    max_pages: int | None = None,
    sleep_s: float = 0.35,
) -> list[dict[str, Any]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    first = fetch_list_page(category_id, 1)
    total_pages = int((first.get("page_info") or {}).get("total_pages") or 1)
    total_count = first.get("total_count")
    if max_pages is not None:
        total_pages = min(total_pages, max_pages)
    print(f"[list] category={category_id} total_count={total_count} pages={total_pages}")

    items: list[dict[str, Any]] = []
    for page in range(1, total_pages + 1):
        data = first if page == 1 else fetch_list_page(category_id, page)
        (RAW_DIR / f"list_p{page:03d}.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        batch = data.get("items") or []
        items.extend(batch)
        print(f"[list] page {page}/{total_pages} +{len(batch)} (cum={len(items)})")
        if page < total_pages:
            time.sleep(sleep_s)
    return items


def map_list_item(item: dict[str, Any], scraped_at: str) -> dict[str, Any]:
    attrs = _attr_map(item)
    model = (item.get("name") or "").strip()
    url_key = item.get("url_key") or model.lower()
    headline = attrs.get("seo_headline") or ""
    shutter = None
    hl = headline.lower()
    if "global shutter" in hl:
        shutter = "Global"
    elif "rolling shutter" in hl:
        shutter = "Rolling"
    # Prefer model-name mono/color (Basler um/uc/gm/gc/…)
    color = parse_basler_color(model)
    if not color:
        if re.search(r"\bmono\b", hl):
            color = "Mono"
        elif re.search(r"\bcolor\b", hl):
            color = "Color"

    return {
        "brand": "Basler",
        "model": model,
        "sku": item.get("sku"),
        "series": series_from_model(model),
        "sensor": attrs.get("sensorname"),
        "res_w": None,
        "res_h": None,
        "res_text": None,
        "pixel_um": None,
        "optical_format": attrs.get("sensorsize_optical"),
        "shutter": normalize_shutter(shutter),
        "color": normalize_color(color) if color else None,
        "color_zh": ("黑白" if color == "Mono" else ("彩色" if color == "Color" else None)),
        "mp": parse_mp(attrs.get("sensor_resolution_mp")),
        "fps": parse_fps(attrs.get("sensor_framerate")),
        "interface": normalize_interface(attrs.get("interface")),
        "lens_mount": None,
        "url": SHOP_URL.format(url_key=url_key),
        "docs_url": DOCS_URL.format(model=model.lower()),
        "source": "baslerweb.com/api/magento/products",
        "status": "list_only",
        "scraped_at": scraped_at,
        "remark": (headline[:300] if headline else None),
    }


def enrich_from_docs(row: dict[str, Any], sleep_s: float = 1.0) -> dict[str, Any]:
    """Fill resolution / pixel / color / shutter / lens from docs.baslerweb.com."""
    model = row["model"]
    # docs site uses lowercase slugs only
    url = DOCS_URL.format(model=model.lower())
    row["docs_url"] = url
    try:
        r = SESSION.get(url, timeout=45)
        if r.status_code == 404:
            row["status"] = "list_only_docs_404"
            time.sleep(sleep_s)
            return row
        r.raise_for_status()
    except requests.RequestException as e:
        row["status"] = f"list_only_docs_err:{type(e).__name__}"
        time.sleep(sleep_s)
        return row

    html = r.text
    (RAW_DIR / "docs").mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.-]+", "_", model)
    (RAW_DIR / "docs" / f"{safe}.html").write_text(html, encoding="utf-8")

    def cell_after(label: str) -> str | None:
        # Match markdown-rendered or HTML table label then value.
        # docs.baslerweb.com often ships as HTML with <td>Label</td><td>value</td>
        pat = re.compile(
            rf">{re.escape(label)}\s*</t[dh][^>]*>\s*<t[dh][^>]*>(.*?)</t[dh]>",
            re.I | re.S,
        )
        m = pat.search(html)
        if not m:
            # fallback: plain text "Label .... value"
            pat2 = re.compile(
                rf"{re.escape(label)}\s+([^\n<]{{3,200}})", re.I
            )
            m2 = pat2.search(html)
            if not m2:
                return None
            return re.sub(r"\s+", " ", m2.group(1)).strip()
        text = re.sub(r"<[^>]+>", " ", m.group(1))
        text = re.sub(r"\s+", " ", text).strip()
        return text or None

    res_block = cell_after("Resolution (H x V Pixels)") or cell_after(
        "Resolution (H x V)"
    )
    if res_block:
        full = re.search(
            r"(\d+\s*[x×]\s*\d+)\s*\(full resolution\)", res_block, re.I
        )
        target = full.group(1) if full else res_block
        w, h, text = parse_resolution_hv(target)
        row["res_w"], row["res_h"], row["res_text"] = w, h, text

    pix = cell_after("Pixel Size (H x V)") or cell_after("Pixel Size")
    if pix:
        row["pixel_um"] = parse_pixel_um(pix)

    mono = cell_after("Mono / Color") or cell_after("Mono/Color")
    if mono:
        row["color"] = normalize_color(mono.split()[0] if mono else mono)

    sensor_type = cell_after("Sensor Type") or ""
    if "global shutter" in sensor_type.lower():
        row["shutter"] = "Global"
    elif "rolling shutter" in sensor_type.lower():
        row["shutter"] = "Rolling"
    # also scan full page for shutter phrase near sensor
    if not row.get("shutter"):
        if re.search(r"global shutter", html, re.I):
            row["shutter"] = "Global"
        elif re.search(r"rolling shutter", html, re.I):
            row["shutter"] = "Rolling"

    mount = cell_after("Lens Mount")
    if mount:
        row["lens_mount"] = mount.split()[0]

    fam = cell_after("Product Family")
    if fam:
        fam_clean = re.sub(r"\s+", " ", fam).strip()
        if fam_clean:
            row["series"] = fam_clean.split("http")[0].strip()[:80]

    # Consider enriched if we got any geometric field
    if row.get("res_w") or row.get("pixel_um") or row.get("lens_mount"):
        row["status"] = "docs_enriched"
        row["source"] = "baslerweb.com/api/magento+docs.baslerweb.com"
    else:
        row["status"] = "list_only_docs_no_fields"
    time.sleep(sleep_s)
    return row


def write_outputs(rows: list[dict[str, Any]], prefix: str = "basler_cameras") -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    json_path = CLEAN_DIR / f"{prefix}.json"
    csv_path = CLEAN_DIR / f"{prefix}.csv"
    json_path.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not rows:
        print("[out] no rows")
        return
    fields = list(rows[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"[out] {json_path} ({len(rows)} rows)")
    print(f"[out] {csv_path}")

    # Reverse chip list from this brand's cameras
    try:
        from scrapers.lib.build_chip_index import build_index, write_outputs as write_chips

        chips = build_index(rows)
        write_chips(chips, prefix="basler_sensors")
    except Exception as e:
        print(f"[chip-index] skipped: {e}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Basler area-scan scraper")
    ap.add_argument("--category-id", default=DEFAULT_CATEGORY_ID)
    ap.add_argument("--max-pages", type=int, default=None, help="limit list pages")
    ap.add_argument(
        "--max-enrich",
        type=int,
        default=0,
        help="enrich first N models from docs.baslerweb.com (0=skip)",
    )
    ap.add_argument("--list-sleep", type=float, default=0.35)
    ap.add_argument("--enrich-sleep", type=float, default=1.0)
    args = ap.parse_args()

    scraped_at = date.today().isoformat()
    raw_items = fetch_all_list(
        args.category_id, max_pages=args.max_pages, sleep_s=args.list_sleep
    )
    rows = [map_list_item(it, scraped_at) for it in raw_items]

    # de-dupe by model
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for r in rows:
        if r["model"] in seen:
            continue
        seen.add(r["model"])
        deduped.append(r)
    rows = deduped

    if args.max_enrich > 0:
        n = min(args.max_enrich, len(rows))
        print(f"[enrich] docs for first {n} models…")
        for i in range(n):
            print(f"[enrich] {i+1}/{n} {rows[i]['model']}")
            rows[i] = enrich_from_docs(rows[i], sleep_s=args.enrich_sleep)

    write_outputs(rows)

    # quick summary
    series_counts: dict[str, int] = {}
    for r in rows:
        series_counts[r["series"] or "?"] = series_counts.get(r["series"] or "?", 0) + 1
    print("[summary] series:", dict(sorted(series_counts.items(), key=lambda x: -x[1])[:12]))
    with_sensor = sum(1 for r in rows if r.get("sensor"))
    print(f"[summary] with sensor: {with_sensor}/{len(rows)}")
    enriched = sum(1 for r in rows if r.get("status") == "docs_enriched")
    print(f"[summary] docs_enriched: {enriched}")


if __name__ == "__main__":
    main()
