"""Probe LUCID WP JSON + camera product selector."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "lucid"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://thinklucid.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/html, */*",
    }
)


def main() -> None:
    apis = [
        f"{BASE}/wp-json/wp/v2/product?per_page=100&page=1",
        f"{BASE}/wp-json/wc/store/products?per_page=100",
        f"{BASE}/wp-json/wc/v3/products?per_page=100",
        f"{BASE}/wp-json/wp/v2/product?per_page=100&page=1&_fields=id,slug,link,title,meta",
        f"{BASE}/wp-json/",
        f"{BASE}/camera-product-selector/",
        f"{BASE}/lucid-machine-vision-cameras/",
        f"{BASE}/phoenix-machine-vision/",
        f"{BASE}/atlas-5gige-machine-vision/",
        f"{BASE}/atlas10-10gige-poe-pregius-s/",
        f"{BASE}/product/atlas-5-mp-imx250/",
        f"{BASE}/product/phoenix-5-0-mp-imx250/",
        f"{BASE}/sitemap_index.xml",
        f"{BASE}/product-sitemap.xml",
        f"{BASE}/wp-sitemap-posts-product-1.xml",
    ]
    for url in apis:
        try:
            r = SESSION.get(url, timeout=50)
            print("===", r.status_code, len(r.content), r.headers.get("content-type", "")[:50])
            print(url)
            ct = r.headers.get("content-type", "")
            slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-50:]
            if "json" in ct or r.text[:1] in "{[":
                (OUT / f"api_{slug}.json").write_bytes(r.content[:800000])
                try:
                    data = r.json()
                    if isinstance(data, list):
                        print(" list", len(data))
                        if data:
                            print(" keys", list(data[0].keys())[:20] if isinstance(data[0], dict) else type(data[0]))
                            print(" sample", str(data[0])[:300])
                    elif isinstance(data, dict):
                        print(" dict keys", list(data.keys())[:20])
                except Exception as e:
                    print(" json parse", e)
            else:
                (OUT / f"page_{slug}.html").write_text(r.text, encoding="utf-8", errors="ignore")
                soup = BeautifulSoup(r.text, "html.parser")
                title = soup.title.get_text(strip=True) if soup.title else ""
                print(" title", title[:70])
                # product links
                plinks = sorted(
                    {
                        a.get("href", "")
                        for a in soup.find_all("a", href=True)
                        if "/product/" in a.get("href", "")
                    }
                )
                print(" product links", len(plinks))
                for L in plinks[:15]:
                    print("  ", L[:110])
                # tables
                print(" tables", len(soup.find_all("table")))
                # specs keywords
                text = soup.get_text("\n", strip=True)
                for line in text.splitlines():
                    if re.search(r"IMX|resolution|fps|GigE|sensor|PHX|ATL|TRI", line, re.I) and len(line) < 100:
                        print("  T", line[:90])
                        break
                # next data
                if "__NEXT_DATA__" in r.text:
                    print(" has NEXT_DATA")
                for sc in soup.find_all("script"):
                    t = sc.string or ""
                    if len(t) > 500 and ("product" in t.lower() or "camera" in t.lower() or "imx" in t.lower()):
                        print(" inline script", len(t), t[:200].replace("\n", " "))
                        break
        except Exception as e:
            print("ERR", url, e)


if __name__ == "__main__":
    main()
