"""Extract product model pages and parse one detail page."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "hamamatsu"
BASE = "https://www.hamamatsu.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 Chrome/122",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

CATS = [
    "/eu/en/product/cameras/tdi-cameras.html",
    "/eu/en/product/cameras/board-level-tdi-cameras.html",
    "/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras.html",
    "/eu/en/product/cameras/x-ray-line-scan-cameras/dual-energy-x-ray-line-scan-cameras.html",
    "/eu/en/product/cameras/x-ray-tdi-cameras.html",
]


def main() -> None:
    product_urls: dict[str, str] = {}
    for path in CATS:
        url = BASE + path
        r = S.get(url, timeout=50)
        print(path, r.status_code, len(r.content))
        if r.status_code != 200:
            continue
        # product detail pages look like .../C10000-801.html
        for m in re.finditer(
            r'href="([^"]*?/product/cameras/[^"]*?C\d{4,}[^"]*?\.html)"', r.text
        ):
            h = urljoin(r.url, m.group(1))
            product_urls[h] = path
        for m in re.finditer(r'href="([^"]*?C\d{4,}[^"]*?\.html)"', r.text):
            h = urljoin(r.url, m.group(1))
            if "/product/cameras/" in h:
                product_urls[h] = path
        codes = sorted(set(re.findall(r"C\d{4,5}(?:-\d+)?(?:-[A-Za-z0-9]+)?", r.text)))
        # filter noise C0001 etc
        codes = [c for c in codes if not re.match(r"C000\d", c)]
        print("  codes", codes)

    print("products", len(product_urls))
    for u, src in sorted(product_urls.items()):
        print(" ", u, "from", src)
    (OUT / "product_urls.json").write_text(
        json.dumps(product_urls, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # detail pages
    rows = []
    for url in sorted(product_urls.keys()):
        r = S.get(url, timeout=50)
        print("\nDETAIL", r.status_code, url)
        if r.status_code != 200:
            continue
        mid = re.search(r"(C\d{4,}[^/]*?)(?:\.html)?$", url)
        model = mid.group(1) if mid else url.rsplit("/", 1)[-1]
        (OUT / f"detail_{model}.html").write_text(
            r.text[:500000], encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        print(" title", title[:100])
        specs: dict[str, str] = {}
        for tr in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2:
                k, v = cells[0], cells[1]
                if k and v and len(k) < 60:
                    specs[k] = v
        # dl
        for dl in soup.find_all("dl"):
            dts = dl.find_all("dt")
            dds = dl.find_all("dd")
            for dt, dd in zip(dts, dds):
                k = dt.get_text(" ", strip=True)
                v = dd.get_text(" ", strip=True)
                if k and v:
                    specs[k] = v
        print(" specs keys", list(specs.keys())[:20])
        for k, v in list(specs.items())[:15]:
            print(f"  {k} = {v[:100]}")
        # text patterns
        text = soup.get_text("\n", strip=True)
        for line in text.splitlines():
            if re.search(
                r"line rate|resolution|pixel size|TDI stage|interface|pixels",
                line,
                re.I,
            ) and len(line) < 140:
                print("  LINE:", line)
        rows.append({"model": model, "url": url, "title": title, "specs": specs})

    (OUT / "details_summary.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
