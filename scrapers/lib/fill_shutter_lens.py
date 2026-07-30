"""
Fill lens_mount + shutter (曝光模式) for basler_cameras.

Sources (priority):
1) Model name: (S-Mount)/(CS-Mount)/(C-Mount)/(No-Mount)
2) Same sensor sibling already filled (shutter especially)
3) docs.baslerweb.com clean slug
4) shop page payload
5) Series defaults (ace/ace2 → C-mount, etc.)

Usage:
  python -m scrapers.lib.fill_shutter_lens
  python -m scrapers.lib.enrich_basler_list   # re-export xlsx
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import requests

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.lib.fill_res_round2 import (  # noqa: E402
    clean_model_slug,
    docs_slug_candidates,
    fetch_docs,
    fetch_shop,
    parse_docs_html,
    parse_shop_html,
)
from scrapers.lib.normalize import normalize_shutter  # noqa: E402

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

# series / family defaults when docs unavailable
SERIES_LENS_DEFAULT = {
    "ace": "C-mount",
    "ace 2": "C-mount",
    "ace U": "C-mount",
    "med ace": "C-mount",
    "pulse": "C-mount",
    "boost": "C-mount",  # many boost are C; large format corrected by docs if available
}


def normalize_lens(value: str | None) -> str | None:
    if not value:
        return None
    s = value.strip().rstrip(",.;")
    s = s.replace("–", "-").replace("—", "-")
    low = s.lower().replace(" ", "")
    mapping = {
        "c-mount": "C-mount",
        "cmount": "C-mount",
        "cs-mount": "CS-mount",
        "csmount": "CS-mount",
        "s-mount": "S-mount",
        "smount": "S-mount",
        "m12": "S-mount",
        "m12-mount": "S-mount",
        "f-mount": "F-mount",
        "fmount": "F-mount",
        "no-mount": "No-mount",
        "nomount": "No-mount",
        "universal": "Universal",  # dart headboard style sometimes
    }
    if low in mapping:
        return mapping[low]
    # M42 / M58 / M72
    m = re.match(r"(m\d+(?:\.\d+)?(?:x[\d.]+)?)-?mount?", s, re.I)
    if m:
        return m.group(0).replace("Mount", "mount")
    if re.match(r"m\d+", low):
        return s
    return s


def lens_from_model(model: str) -> str | None:
    """Parse mount from Basler shop model name parentheses."""
    raw = model or ""
    patterns = [
        (r"\(S-Mount\)", "S-mount"),
        (r"\(CS-Mount\)", "CS-mount"),
        (r"\(C-Mount\)", "C-mount"),
        (r"\(F-Mount\)", "F-mount"),
        (r"\(No-Mount\)", "No-mount"),
        (r"\(M\d+[^)]*Mount\)", None),  # capture below
    ]
    for pat, val in patterns:
        m = re.search(pat, raw, re.I)
        if m:
            if val:
                return val
            inner = m.group(0).strip("()")
            return normalize_lens(inner)
    return None


def shutter_from_text(text: str | None) -> str | None:
    if not text:
        return None
    t = text.lower()
    if "global" in t and "rolling" in t:
        return "Global & Rolling"
    if "global shutter" in t or re.search(r"\bglobal\b", t):
        # avoid "global feature"
        if "shutter" in t or "global shutter" in t:
            return "Global"
    if "rolling shutter" in t:
        return "Rolling"
    return normalize_shutter(text)


def enrich_shop_for_lens_shutter(url: str) -> dict[str, Any]:
    if not url:
        return {}
    try:
        r = SESSION.get(url, timeout=45)
    except requests.RequestException:
        return {}
    if r.status_code != 200:
        return {}
    html = r.text
    out: dict[str, Any] = {}

    # lens mount in payload
    m = re.search(r'lens_mount[^"]*","([^"]+)"', html, re.I)
    if not m:
        m = re.search(r'"Lens Mount","([^"]+)"', html, re.I)
    if not m:
        m = re.search(r"Lens Mount\",\"([^\"]+)\"", html)
    if m:
        out["lens_mount"] = normalize_lens(m.group(1).split(",")[0])

    # shutter
    m = re.search(r'sensor_shutter","Shutter".{0,80}"(Global[^"]*|Rolling[^"]*)"', html, re.I)
    if not m:
        m = re.search(r'"(Global Shutter|Rolling Shutter|Global & Rolling Shutter)"', html, re.I)
    if m:
        out["shutter"] = shutter_from_text(m.group(1))

    # from parse_shop free text
    shop = parse_shop_html(html)
    if shop.get("shutter") and not out.get("shutter"):
        out["shutter"] = shop["shutter"]

    # seo headline may say Global Shutter
    if not out.get("shutter"):
        m = re.search(r"(Global Shutter|Rolling Shutter)", html, re.I)
        if m:
            out["shutter"] = shutter_from_text(m.group(1))

    return out


def fetch_docs_lens_shutter(slug: str) -> dict[str, Any] | None:
    info = fetch_docs(slug)
    if not info:
        # fetch_docs requires res_w; some pages may fail that check
        url = f"https://docs.baslerweb.com/{slug}"
        try:
            r = SESSION.get(url, timeout=45)
        except requests.RequestException:
            return None
        if r.status_code != 200:
            return None
        info = parse_docs_html(r.text)
        info["docs_url"] = url
    out: dict[str, Any] = {}
    if info.get("lens_mount"):
        out["lens_mount"] = normalize_lens(str(info["lens_mount"]))
    if info.get("shutter"):
        out["shutter"] = shutter_from_text(str(info["shutter"]))
    # parse again for lens if missing
    if not out.get("lens_mount") or not out.get("shutter"):
        try:
            r = SESSION.get(info.get("docs_url") or f"https://docs.baslerweb.com/{slug}", timeout=45)
            if r.status_code == 200:
                more = parse_docs_html(r.text)
                if more.get("lens_mount") and not out.get("lens_mount"):
                    out["lens_mount"] = normalize_lens(str(more["lens_mount"]))
                if more.get("shutter") and not out.get("shutter"):
                    out["shutter"] = shutter_from_text(str(more["shutter"]))
        except requests.RequestException:
            pass
    return out or None


def main() -> None:
    rows = json.loads(CAM_JSON.read_text(encoding="utf-8"))
    print(
        f"before shutter missing={sum(1 for r in rows if not r.get('shutter'))} "
        f"lens missing={sum(1 for r in rows if not r.get('lens_mount'))}"
    )

    # normalize existing messy values
    for r in rows:
        if r.get("lens_mount"):
            r["lens_mount"] = normalize_lens(str(r["lens_mount"]))
        if r.get("shutter"):
            r["shutter"] = shutter_from_text(str(r["shutter"])) or r["shutter"]

    # --- pass 1: model name mount ---
    n_model = 0
    for r in rows:
        mnt = lens_from_model(r.get("model") or "")
        if mnt and not r.get("lens_mount"):
            r["lens_mount"] = mnt
            n_model += 1
        elif mnt and r.get("lens_mount") in (None, "Universal"):
            # model-explicit mount wins over vague Universal when present
            if mnt != "No-mount" or "No-Mount" in (r.get("model") or ""):
                r["lens_mount"] = mnt
                n_model += 1
    print(f"[pass1] lens from model name: {n_model}")

    # --- pass 2: sibling by sensor (shutter) ---
    by_sensor_shutter: dict[str, str] = {}
    by_sensor_lens: dict[str, str] = {}
    for r in rows:
        sk = (r.get("sensor") or "").upper().replace(" ", "")
        if not sk:
            continue
        if r.get("shutter") and sk not in by_sensor_shutter:
            by_sensor_shutter[sk] = r["shutter"]
        if r.get("lens_mount") and sk not in by_sensor_lens:
            # only propagate if not dart-specific mount diversity
            if r.get("series") not in ("dart",) and "Mount" not in (r.get("model") or ""):
                by_sensor_lens[sk] = r["lens_mount"]

    n_sib_s = n_sib_l = 0
    for r in rows:
        sk = (r.get("sensor") or "").upper().replace(" ", "")
        if sk and not r.get("shutter") and sk in by_sensor_shutter:
            r["shutter"] = by_sensor_shutter[sk]
            n_sib_s += 1
        # lens: only for non-dart without explicit mount variants
        if (
            sk
            and not r.get("lens_mount")
            and sk in by_sensor_lens
            and r.get("series") not in ("dart",)
            and not re.search(r"\(.*Mount\)", r.get("model") or "", re.I)
        ):
            r["lens_mount"] = by_sensor_lens[sk]
            n_sib_l += 1
    print(f"[pass2] shutter from sensor sibling: {n_sib_s}, lens: {n_sib_l}")

    # --- pass 3: docs for unique clean slugs still missing ---
    # Skip pure lens-default candidates (ace/ace2) if only lens missing — pass6 handles them.
    need_docs: dict[str, list[dict]] = defaultdict(list)
    defaultable = {k.lower() for k in SERIES_LENS_DEFAULT}

    def needs_docs(r: dict) -> bool:
        if not r.get("shutter"):
            return True
        if not r.get("lens_mount"):
            series = (r.get("series") or "").lower()
            if any(series == d or series.startswith(d) for d in defaultable):
                return False  # series default OK
            return True
        return False

    for r in rows:
        if not needs_docs(r):
            continue
        slug = clean_model_slug(r.get("model") or "")
        if slug:
            need_docs[slug].append(r)

    print(f"[pass3] unique slugs to try docs: {len(need_docs)}")
    docs_cache: dict[str, dict[str, Any]] = {}
    n_docs = 0
    for i, (slug, cams) in enumerate(sorted(need_docs.items()), 1):
        # skip if all already complete after previous passes
        if all(c.get("shutter") and c.get("lens_mount") for c in cams):
            continue
        info = None
        for cand in docs_slug_candidates(cams[0].get("model") or slug):
            if cand in docs_cache:
                info = docs_cache[cand]
                break
            info = fetch_docs_lens_shutter(cand)
            time.sleep(0.35)
            docs_cache[cand] = info or {}
            if info and (info.get("shutter") or info.get("lens_mount")):
                break
        if not info:
            continue
        for c in cams:
            changed = False
            if not c.get("shutter") and info.get("shutter"):
                c["shutter"] = info["shutter"]
                changed = True
            if not c.get("lens_mount") and info.get("lens_mount"):
                c["lens_mount"] = info["lens_mount"]
                changed = True
            if info.get("docs_url"):
                c["docs_url"] = info["docs_url"]
            if changed:
                n_docs += 1
                c["status"] = ((c.get("status") or "") + "+lens_shutter_docs").strip("+")
        if i % 40 == 0:
            print(f"  ... docs {i}/{len(need_docs)}")
    print(f"[pass3] rows updated from docs: {n_docs}")

    # --- pass 4: shop for still missing (limit: unique urls) ---
    still = [r for r in rows if not r.get("shutter") or not r.get("lens_mount")]
    urls = {}
    for r in still:
        u = r.get("url")
        if u:
            urls.setdefault(u, []).append(r)
    print(f"[pass4] shop urls: {len(urls)}")
    n_shop = 0
    for j, (url, cams) in enumerate(urls.items(), 1):
        if all(c.get("shutter") and c.get("lens_mount") for c in cams):
            continue
        info = enrich_shop_for_lens_shutter(url)
        time.sleep(0.3)
        if not info:
            continue
        for c in cams:
            if not c.get("shutter") and info.get("shutter"):
                c["shutter"] = info["shutter"]
                n_shop += 1
            if not c.get("lens_mount") and info.get("lens_mount"):
                c["lens_mount"] = info["lens_mount"]
                n_shop += 1
        if j % 30 == 0:
            print(f"  ... shop {j}/{len(urls)}")
    print(f"[pass4] field fills from shop: {n_shop}")

    # refresh sensor shutter map and fill remaining shutter
    by_sensor_shutter = {}
    for r in rows:
        sk = (r.get("sensor") or "").upper().replace(" ", "")
        if sk and r.get("shutter"):
            by_sensor_shutter[sk] = r["shutter"]
    n_sib2 = 0
    for r in rows:
        sk = (r.get("sensor") or "").upper().replace(" ", "")
        if sk and not r.get("shutter") and sk in by_sensor_shutter:
            r["shutter"] = by_sensor_shutter[sk]
            n_sib2 += 1
    print(f"[pass5] shutter sibling again: {n_sib2}")

    # --- pass 6: series defaults for lens only ---
    n_def = 0
    for r in rows:
        if r.get("lens_mount"):
            continue
        series = (r.get("series") or "").lower()
        # normalize series keys
        for key, lens in SERIES_LENS_DEFAULT.items():
            if series == key.lower() or series.startswith(key.lower()):
                r["lens_mount"] = lens
                r["status"] = ((r.get("status") or "") + "+lens_default").strip("+")
                remark = r.get("remark") or ""
                if "lens default" not in remark:
                    r["remark"] = (remark + " | lens default by series").strip(" |")
                n_def += 1
                break
    print(f"[pass6] lens series default: {n_def}")

    # remark from headline shutter if still missing
    n_head = 0
    for r in rows:
        if r.get("shutter"):
            continue
        sh = shutter_from_text(r.get("remark") or "")
        if sh:
            r["shutter"] = sh
            n_head += 1
    print(f"[pass7] shutter from remark/seo: {n_head}")

    CAM_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"after shutter missing={sum(1 for r in rows if not r.get('shutter'))} "
        f"lens missing={sum(1 for r in rows if not r.get('lens_mount'))}"
    )
    from collections import Counter

    print("shutter", Counter(r.get("shutter") for r in rows))
    print("lens", Counter(r.get("lens_mount") for r in rows))
    still_s = [r["model"] for r in rows if not r.get("shutter")]
    still_l = [r["model"] for r in rows if not r.get("lens_mount")]
    if still_s:
        print("still no shutter sample:", still_s[:15])
    if still_l:
        print("still no lens sample:", still_l[:15])


if __name__ == "__main__":
    main()
