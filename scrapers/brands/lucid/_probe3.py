"""Inspect LUCID product API attributes + detail table."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "lucid"
BASE = "https://thinklucid.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json, text/html, */*",
    }
)


def main() -> None:
    # paginate wp products
    all_prods = []
    for page in range(1, 20):
        r = SESSION.get(
            f"{BASE}/wp-json/wp/v2/product",
            params={"per_page": 100, "page": page, "status": "publish"},
            timeout=60,
        )
        print("page", page, r.status_code, len(r.content))
        if r.status_code != 200:
            break
        data = r.json()
        if not data:
            break
        all_prods.extend(data)
        if len(data) < 100:
            break
    print("total products", len(all_prods))
    (OUT / "wp_products_all.json").write_text(
        json.dumps(all_prods, ensure_ascii=False, indent=2)[:],
        encoding="utf-8",
    )

    # categories from store API
    cats = Counter()
    camera_slugs = []
    for p in all_prods:
        slug = p.get("slug") or ""
        title = (p.get("title") or {}).get("rendered") or ""
        cats[slug.split("-")[0] if slug else "?"] += 1
        # skip accessories/cables
        if re.search(
            r"cable|tripod|mount|card|adapter|heatsink|lens|power|switch|nic|poe-injector",
            slug + title,
            re.I,
        ):
            continue
        if re.search(
            r"atlas|phoenix|triton|helios|tri\d|phx|atl",
            slug + title,
            re.I,
        ):
            camera_slugs.append((slug, title, p.get("link")))
    print("prefix counts", cats.most_common(20))
    print("camera-ish", len(camera_slugs))
    for s, t, l in camera_slugs[:15]:
        print(" ", s, "|", t[:60])

    # store API sample with attributes
    r = SESSION.get(f"{BASE}/wp-json/wc/store/products", params={"per_page": 5, "page": 1}, timeout=40)
    store = r.json()
    for p in store[:2]:
        print("\nSTORE", p.get("name"), p.get("slug"))
        print(" attrs", p.get("attributes"))
        print(" cats", p.get("categories"))
        print(" short", re.sub(r"<[^>]+>", " ", p.get("short_description") or "")[:200])

    # detail page specs
    detail = "https://thinklucid.com/product/atlas-5-mp-imx250/"
    rd = SESSION.get(detail, timeout=50)
    soup = BeautifulSoup(rd.text, "html.parser")
    print("\nDETAIL tables", len(soup.find_all("table")))
    for ti, t in enumerate(soup.find_all("table")[:5]):
        print("--- table", ti)
        for tr in t.find_all("tr")[:15]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                print(" ", cells)
    # variation / SKU
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(sc.string or "")
            print("ld type", d.get("@type") if isinstance(d, dict) else type(d))
            if isinstance(d, dict) and d.get("@type") == "Product":
                print(json.dumps(d, indent=2)[:1500])
        except Exception:
            pass
    # form variations
    for sc in soup.find_all("script"):
        t = sc.string or ""
        if "product_variations" in t or "variation_id" in t:
            print("var script", len(t))
            m = re.search(r"product_variations\"?\s*[:=]\s*(\[[\s\S]{0,5000}\])", t)
            if m:
                print(m.group(1)[:800])


if __name__ == "__main__":
    main()
