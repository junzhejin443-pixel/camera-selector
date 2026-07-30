"""Probe Do3Think WooCommerce categories for line-scan products."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests

BASE = "https://en.do3think.com"
CN = "https://www.do3think.com"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "do3think"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 Chrome/120",
        "Accept": "application/json",
    }
)


def main() -> None:
    # product categories
    for base in (BASE, CN):
        url = f"{base}/wp-json/wc/store/v1/products/categories"
        try:
            r = S.get(url, params={"per_page": 100}, timeout=40)
            print(base, "cats", r.status_code, len(r.content))
            if r.status_code != 200:
                continue
            cats = r.json()
            (OUT / f"categories_{'en' if 'en.' in base else 'cn'}.json").write_text(
                json.dumps(cats, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            for c in cats:
                name = c.get("name") or ""
                cid = c.get("id")
                count = c.get("count")
                slug = c.get("slug")
                if re.search(
                    r"line|scan|area|camera|tdi|product", name + (slug or ""), re.I
                ):
                    print(f"  {cid:5} count={count:4} {slug:40} {name}")
        except Exception as e:
            print(base, "FAIL", e)

    # try common category ids / product-category slugs
    for cid in [151, 152, 153, 150, 149, 148, 147, 146, 145, 144, 160, 161, 162]:
        r = S.get(
            f"{BASE}/wp-json/wc/store/v1/products",
            params={"category": cid, "per_page": 5, "page": 1},
            timeout=40,
        )
        if r.status_code != 200:
            print("cid", cid, r.status_code)
            continue
        total = r.headers.get("X-WP-Total")
        items = r.json() if r.text.startswith("[") else []
        n = len(items) if isinstance(items, list) else 0
        if n or (total and total != "0"):
            names = []
            if isinstance(items, list):
                names = [x.get("name") for x in items[:3]]
            print(f"cid={cid} total={total} n={n} sample={names}")

    # product category pages
    for path in [
        "/product-category/area-scan-cameras/",
        "/product-category/line-scan-cameras/",
        "/product-category/line-scan/",
        "/product-category/cameras/",
    ]:
        r = S.get(BASE + path, timeout=40, allow_redirects=True)
        print("page", path, r.status_code, r.url[:90], len(r.content))
        if r.status_code == 200 and "line" in path:
            # extract category id from html
            for m in re.findall(r"product_cat[^\d]*(\d+)|category[=:](\d+)", r.text[:50000]):
                print("  idhit", m)
            for m in re.findall(r'"id":(\d+),"name":"[^"]*[Ll]ine', r.text[:100000]):
                print("  json id", m)


if __name__ == "__main__":
    main()
