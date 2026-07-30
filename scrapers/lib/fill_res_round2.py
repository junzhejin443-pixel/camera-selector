"""
Round 2: fill remaining missing resolution on basler_cameras.

Strategies:
1) Clean docs slug (strip mount/tray/parens) — docs.baslerweb.com/{slug}
2) Sibling model docs (same sensor, known working slug)
3) Parse shop page Nuxt payload for resolution / pixel size
4) Sensor-name heuristics for known chips

Then re-export via enrich_basler_list.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import requests

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.normalize import parse_pixel_um, parse_resolution_hv  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"
CAM_JSON = CLEAN / "basler_cameras.json"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
)

# Known silicon specs when docs/shop fail
SENSOR_FALLBACK: dict[str, dict[str, Any]] = {
    "AR0821": {
        "res_w": 3840,
        "res_h": 2160,
        "res_text": "3840x2160",
        "pixel_um": 2.1,
        "note": "onsemi AR0821 typical 8MP",
    },
    "CMV4000": {
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "pixel_um": 5.5,
        "note": "ams CMV4000",
    },
    "CMV4000 NIR-ENHANCED": {
        "res_w": 2048,
        "res_h": 2048,
        "res_text": "2048x2048",
        "pixel_um": 5.5,
        "note": "ams CMV4000 NIR",
    },
    "IMX548": {
        "res_w": 2448,
        "res_h": 2048,
        "res_text": "2448x2048",
        "pixel_um": 2.74,
        "note": "Sony IMX548 Pregius S 5MP",
    },
}


def clean_model_slug(model: str) -> str:
    """Build docs-friendly slug: daA2448-70uc (S-Mount) -> daa2448-70uc"""
    s = model.strip()
    s = re.sub(r"\s*-\s*Tray\s*\([^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s*\([^)]*\)", "", s)  # (No-Mount), (Mono), ...
    s = s.strip().lower()
    s = re.sub(r"\s+", "", s)
    return s


def docs_slug_candidates(model: str) -> list[str]:
    base = clean_model_slug(model)
    cands = [base]
    # NIR variants: try without nir, with nir
    if base.endswith("nir"):
        cands.append(base[:-3])  # drop nir
        cands.append(base)
    # aca2040-180kmnir special
    m = re.match(r"(aca\d+-\d+[a-z]+)(nir|uv|swir)?$", base, re.I)
    if m:
        cands.append(m.group(1))
        if m.group(2):
            cands.append(m.group(1) + m.group(2))
    # unique preserve order
    seen = set()
    out = []
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def parse_docs_html(html: str) -> dict[str, Any]:
    def cell_after(label: str) -> str | None:
        pat = re.compile(
            rf">{re.escape(label)}\s*</t[dh][^>]*>\s*<t[dh][^>]*>(.*?)</t[dh]>",
            re.I | re.S,
        )
        m = pat.search(html)
        if not m:
            pat2 = re.compile(rf"{re.escape(label)}\s+([^\n<]{{3,200}})", re.I)
            m2 = pat2.search(html)
            return re.sub(r"\s+", " ", m2.group(1)).strip() if m2 else None
        text = re.sub(r"<[^>]+>", " ", m.group(1))
        return re.sub(r"\s+", " ", text).strip() or None

    out: dict[str, Any] = {}
    res_block = cell_after("Resolution (H x V Pixels)") or cell_after("Resolution (H x V)")
    if res_block:
        full = re.search(r"(\d+\s*[x×]\s*\d+)\s*\(full resolution\)", res_block, re.I)
        target = full.group(1) if full else res_block
        w, h, text = parse_resolution_hv(target)
        out["res_w"], out["res_h"], out["res_text"] = w, h, text

    pix = cell_after("Pixel Size (H x V)") or cell_after("Pixel Size")
    if pix:
        out["pixel_um"] = parse_pixel_um(pix)

    mount = cell_after("Lens Mount")
    if mount:
        out["lens_mount"] = mount.split()[0]

    st = cell_after("Sensor Type") or ""
    if "global shutter" in st.lower() or re.search(r"global shutter", html, re.I):
        out["shutter"] = "Global"
    elif "rolling shutter" in st.lower() or re.search(r"rolling shutter", html, re.I):
        out["shutter"] = "Rolling"

    optic = cell_after("Sensor Format")
    if optic:
        out["optical_format"] = optic.split()[0] if optic else optic

    return out


def fetch_docs(slug: str) -> dict[str, Any] | None:
    url = f"https://docs.baslerweb.com/{slug}"
    try:
        r = SESSION.get(url, timeout=45)
    except requests.RequestException:
        return None
    if r.status_code != 200 or "Resolution" not in r.text:
        return None
    info = parse_docs_html(r.text)
    if info.get("res_w"):
        info["docs_url"] = url
        info["source_method"] = f"docs:{slug}"
        return info
    return None


def parse_shop_html(html: str) -> dict[str, Any]:
    """Pull resolution / pixel from shop Nuxt payload text."""
    out: dict[str, Any] = {}
    # pixel size phrases
    m = re.search(
        r'pixel_size_horizontal_x_vertical","Pixel Size \(H x V\)","([^"]+)"',
        html,
        re.I,
    )
    if m:
        out["pixel_um"] = parse_pixel_um(m.group(1))

    # resolution patterns in payload
    for pat in [
        r'Resolution \(H x V Pixels\)","([^"]+)"',
        r'sensor_resolution[^"]*","([^"]*\d+\s*[x×]\s*\d+[^"]*)"',
        r'"(\d{3,5})\s*[x×]\s*(\d{3,5})\s*(?:pixels)?"',
        r"(\d{3,5})\s*[x×]\s*(\d{3,5})\s*\(full resolution\)",
    ]:
        m = re.search(pat, html, re.I)
        if m:
            if m.lastindex and m.lastindex >= 2 and m.group(1).isdigit():
                w, h = int(m.group(1)), int(m.group(2))
                out["res_w"], out["res_h"], out["res_text"] = w, h, f"{w}x{h}"
                break
            else:
                w, h, text = parse_resolution_hv(m.group(1))
                if w:
                    out["res_w"], out["res_h"], out["res_text"] = w, h, text
                    break

    # free text HxV — require plausible sensor resolution (not fps like 180x180)
    if not out.get("res_w"):
        for m in re.finditer(r"(\d{3,5})\s*[x×]\s*(\d{3,5})", html):
            w, h = int(m.group(1)), int(m.group(2))
            if w < 320 or h < 240:
                continue
            if w == h and w < 400:
                continue  # reject fps-like 180x180
            if w * h < 100_000 and w < 640:
                continue
            out["res_w"], out["res_h"], out["res_text"] = w, h, f"{w}x{h}"
            break

    return out


def fetch_shop(url: str) -> dict[str, Any] | None:
    if not url:
        return None
    try:
        r = SESSION.get(url, timeout=45)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    info = parse_shop_html(r.text)
    if info.get("res_w") or info.get("pixel_um"):
        info["source_method"] = "shop_page"
        return info
    return None


def apply_info(row: dict[str, Any], info: dict[str, Any], method: str) -> None:
    for k in ("res_w", "res_h", "res_text", "pixel_um", "shutter", "lens_mount", "optical_format"):
        if info.get(k) is not None and (row.get(k) is None or k.startswith("res")):
            if k.startswith("res") or row.get(k) is None:
                row[k] = info[k]
    if row.get("res_w") and row.get("res_h"):
        row["res_text"] = f"{row['res_w']}x{row['res_h']}"
    if info.get("docs_url"):
        row["docs_url"] = info["docs_url"]
    row["status"] = f"res_round2:{method}"
    prev = row.get("source") or ""
    row["source"] = (prev + "+round2").replace("++", "+")


def main() -> None:
    rows = json.loads(CAM_JSON.read_text(encoding="utf-8"))
    missing = [r for r in rows if not r.get("res_w")]
    print(f"missing before: {len(missing)}")

    # cache by sensor and by clean slug
    cache_sensor: dict[str, dict[str, Any]] = {}
    cache_slug: dict[str, dict[str, Any]] = {}

    # also harvest from already-filled rows with same sensor
    for r in rows:
        if r.get("res_w") and r.get("sensor"):
            sk = r["sensor"].upper()
            if sk not in cache_sensor:
                cache_sensor[sk] = {
                    "res_w": r["res_w"],
                    "res_h": r.get("res_h"),
                    "res_text": r.get("res_text"),
                    "pixel_um": r.get("pixel_um"),
                    "shutter": r.get("shutter"),
                    "optical_format": r.get("optical_format"),
                    "source_method": "sibling_camera",
                }

    for r in missing:
        model = r["model"]
        sensor = (r.get("sensor") or "").strip()
        print(f"\n== {model} | {sensor}")

        # 0) same sensor already filled
        sk = sensor.upper()
        if sk in cache_sensor and cache_sensor[sk].get("res_w"):
            apply_info(r, cache_sensor[sk], "sibling_sensor")
            print(f"  sibling sensor -> {r.get('res_text')}")
            continue

        # 1) docs clean slugs
        found = None
        for slug in docs_slug_candidates(model):
            if slug in cache_slug:
                found = cache_slug[slug]
                break
            print(f"  try docs {slug}")
            info = fetch_docs(slug)
            time.sleep(0.5)
            if info:
                cache_slug[slug] = info
                found = info
                print(f"  docs OK {info.get('res_text')}")
                break
        if found and found.get("res_w"):
            apply_info(r, found, found.get("source_method", "docs"))
            if sk:
                cache_sensor[sk] = {k: found.get(k) for k in found}
            continue

        # 2) shop page
        print(f"  try shop {r.get('url')}")
        shop = fetch_shop(r.get("url") or "")
        time.sleep(0.5)
        if shop and shop.get("res_w"):
            apply_info(r, shop, "shop")
            print(f"  shop OK {r.get('res_text')}")
            if sk:
                cache_sensor[sk] = {k: shop.get(k) for k in shop}
            continue

        # 3) fallback by sensor name
        fb = SENSOR_FALLBACK.get(sk) or SENSOR_FALLBACK.get(sensor)
        # CMV4000 NIR-enhanced
        if not fb and "CMV4000" in sk:
            fb = SENSOR_FALLBACK["CMV4000 NIR-ENHANCED"]
        if fb:
            apply_info(r, fb, "sensor_fallback")
            remark = r.get("remark") or ""
            note = fb.get("note") or ""
            r["remark"] = (remark + f" | res fallback: {note}").strip(" |")
            print(f"  fallback OK {r.get('res_text')}")
            if sk:
                cache_sensor[sk] = dict(fb)
            continue

        print("  STILL MISSING")

    CAM_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    still = sum(1 for r in rows if not r.get("res_w"))
    print(f"\nmissing after: {still} / {len(rows)}")
    if still:
        for r in rows:
            if not r.get("res_w"):
                print(" ", r["model"], r.get("sensor"))


if __name__ == "__main__":
    main()
