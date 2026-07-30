"""Deep probe Optronis series pages, product CPT, and detail specs."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "optronis_probe"
BASE = "https://optronis.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    }
)

CATS = [
    "/en/productcategories/cyclone-plus-series/",
    "/en/productcategories/cyclonefiber-series/",
    "/en/productcategories/cyclone-series/",
    "/produktkategorien/cycloneplus-serie/",
    "/produktkategorien/cyclonefiber-serie/",
    "/produktkategorien/cyclone-serie/",
    "/en/productoverview/",
    "/en/machine-vision-2/",
]


def main() -> None:
    # WP types
    r = S.get(f"{BASE}/wp-json/wp/v2/types", timeout=30)
    print("types", r.status_code)
    if r.status_code == 200:
        print(list(r.json().keys()))

    # try custom post types
    for t in ["produkte", "product", "products", "kamera", "cameras"]:
        u = f"{BASE}/wp-json/wp/v2/{t}"
        rr = S.get(u, params={"per_page": 5}, timeout=30)
        print(t, rr.status_code, rr.headers.get("X-WP-Total"), len(rr.content))
        if rr.status_code == 200:
            try:
                data = rr.json()
                if isinstance(data, list) and data:
                    print("  keys", list(data[0].keys())[:20])
                    print("  sample", data[0].get("slug"), data[0].get("link"))
                    (OUT / f"api_{t}.json").write_text(
                        json.dumps(data, ensure_ascii=False, indent=2)[:50000],
                        encoding="utf-8",
                    )
            except Exception as e:
                print("  parse", e)

    all_product_links: set[str] = set()
    for path in CATS:
        u = BASE + path
        print("\n===", u)
        try:
            r = S.get(u, timeout=40)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.text))
        name = re.sub(r"[^\w]+", "_", path.strip("/"))
        (OUT / f"cat_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:80])
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r"/produkte/|/en/products/|/products/", href, re.I):
                full = href if href.startswith("http") else BASE + href
                all_product_links.add(full.split("?")[0].rstrip("/") + "/")
                print("  product", a.get_text(" ", strip=True)[:40], "->", href[:100])
        tables = soup.find_all("table")
        print("tables", len(tables))
        for i, t in enumerate(tables[:2]):
            rows = t.find_all("tr")
            print(f" t{i} rows={len(rows)}")
            if rows:
                print("  ", [c.get_text(" ", strip=True)[:25] for c in rows[0].find_all(["th", "td"])][:10])
            if len(rows) > 1:
                print("  ", [c.get_text(" ", strip=True)[:25] for c in rows[1].find_all(["th", "td"])][:10])

    print("\n=== unique products", len(all_product_links))
    for h in sorted(all_product_links)[:40]:
        print(h)

    # sample details
    samples = sorted(all_product_links)[:5] or [
        f"{BASE}/en/products/cycloneplus-9/",
        f"{BASE}/produkte/cycloneplus-65/",
        f"{BASE}/produkte/cyclone-5-700/",
    ]
    for u in samples:
        print("\nDETAIL", u)
        try:
            r = S.get(u, timeout=40)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.text), r.url)
        (OUT / ("d_" + re.sub(r"[^\w]+", "_", u)[-50:] + ".html")).write_text(
            r.text, encoding="utf-8", errors="ignore"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for table in soup.find_all("table")[:4]:
            rows = table.find_all("tr")
            print(" table", len(rows))
            for tr in rows[:15]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if cells:
                    print("  ", cells[:5])
        # key specs in text
        text = soup.get_text("\n", strip=True)
        for key in ("Resolution", "Sensor", "Frame", "Interface", "Shutter", "Pixel", "Auflösung"):
            if key in text:
                idx = text.find(key)
                print(" hit", key, text[idx : idx + 100].replace("\n", " | "))


if __name__ == "__main__":
    main()
