"""Deeper Emergent probe: table rows, embedded JSON, selector, sitemaps."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "emergent"
BASE = "https://emergentvisiontec.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def main() -> None:
    # page sitemap
    r = SESSION.get(f"{BASE}/page-sitemap1.xml", timeout=60)
    print("page-sitemap", r.status_code, len(r.content))
    locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
    (OUT / "page-sitemap1.xml").write_text(r.text, encoding="utf-8", errors="replace")
    products = [x for x in locs if "/products/" in x]
    area = [x for x in products if re.search(r"area|eros|bolt|zenith|xtreme|hr-|he-|hb-|hz-|hx-", x, re.I)]
    line = [x for x in products if re.search(r"line|pace|accel|pinnacle|lr-|lb-|lz-", x, re.I)]
    print("product locs", len(products), "area-ish", len(area), "line-ish", len(line))
    for x in sorted(set(products)):
        print(" ", x)

    # analyze eros HTML for model data
    html = (OUT / "page_products_eros-he-10gige-cameras-rdma-area-scan_.html").read_text(
        encoding="utf-8", errors="replace"
    )
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")
    print("\neros tables", len(tables))
    for ti, t in enumerate(tables):
        rows = []
        for tr in t.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        print(f" table {ti} rows={len(rows)}")
        for row in rows[:5]:
            print("  ", row)
        if len(rows) > 5:
            print("  ... last", rows[-1])

    # scripts with json
    for sc in soup.find_all("script"):
        t = sc.string or sc.get_text() or ""
        if not t or len(t) < 50:
            continue
        if re.search(r"HE-\d|model|cameraData|products\s*=", t, re.I):
            print("script len", len(t), "type", sc.get("type"), "src", sc.get("src"))
            # find HE- models
            mods = re.findall(r"\bHE-\d{3,5}[A-Z]?\b", t)
            print("  HE models", sorted(set(mods))[:30], "n=", len(set(mods)))
            if "application/json" in (sc.get("type") or "") or t.strip()[:1] in "[{":
                print("  json head", t[:300].replace("\n", " "))
            # data attributes
            for pat in [r"var\s+\w+\s*=\s*(\[[\s\S]{0,5000}\])", r"(\{[^{}]{0,200}HE-\d[^{}]{0,200}\})"]:
                m = re.search(pat, t)
                if m:
                    print("  match", m.group(0)[:200])

    # all data-* and woocommerce?
    for el in soup.find_all(attrs={"data-models": True}):
        print("data-models", el.get("data-models")[:200])
    # look for table body empty
    for t in tables:
        print("table classes", t.get("class"), "id", t.get("id"))
        print(" inner html sample", str(t)[:500])

    # camera selector page
    r = SESSION.get(
        f"{BASE}/tech-portal/high-speed-gigevision-area-scan-line-scan-tdi-camera-selector/",
        timeout=60,
    )
    (OUT / "selector.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    print("\nselector tables", len(soup.find_all("table")))
    for ti, t in enumerate(soup.find_all("table")[:2]):
        rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in t.find_all("tr")]
        rows = [x for x in rows if any(x)]
        print(f" t{ti} n={len(rows)}")
        for row in rows[:6]:
            print(" ", row)
    # scripts
    for sc in soup.find_all("script"):
        t = sc.string or ""
        if "HE-" in t or "camera" in t.lower() and len(t) > 500:
            mods = re.findall(r"\b(?:HE|HB|HZ|HR|HT|HS|HX|LR|LB|LZ)-\d{3,5}[A-Z]?\b", t)
            if mods:
                print("selector script models", len(set(mods)), sorted(set(mods))[:25])
                (OUT / "selector_script_snip.txt").write_text(t[:50000], encoding="utf-8")

    # try WP pages search
    r = SESSION.get(
        f"{BASE}/wp-json/wp/v2/pages",
        params={"per_page": 100, "search": "area scan"},
        timeout=60,
    )
    print("wp pages search", r.status_code, len(r.content))
    if r.status_code == 200:
        pages = r.json()
        print("n", len(pages))
        for p in pages[:15]:
            print(" ", p.get("slug"), p.get("link"))

    # types
    r = SESSION.get(f"{BASE}/wp-json/wp/v2/types", timeout=40)
    if r.status_code == 200:
        print("types", list(r.json().keys()))


if __name__ == "__main__":
    main()
