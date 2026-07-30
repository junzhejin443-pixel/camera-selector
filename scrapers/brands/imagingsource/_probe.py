"""Probe The Imaging Source product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "imagingsource"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.theimagingsource.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def get(url: str, timeout: int = 50) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):6d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="replace")


def main() -> None:
    paths = [
        "/en-us/product/industrial/",
        "/en-de/product/industrial/",
        "/en-us/product/camerafinder/",
        "/en-de/product/camerafinder/",
        "/en-us/product/",
        "/en-de/product/",
        "/en-us/product/board/",
        "/en-us/product/unique/",
        "/en-us/product/industrial/33u/",
        "/en-us/product/industrial/33g/",
        "/en-us/product/industrial/37u/",
        "/en-us/product/industrial/38u/",
        "/en-us/product/industrial/23u/",
        "/en-us/product/industrial/27u/",
        "/en-us/product/industrial/42u/",
        "/en-us/product/industrial/51u/",
    ]
    series_links: set[str] = set()
    for p in paths:
        r = get(BASE + p)
        if not r:
            continue
        safe = p.strip("/").replace("/", "_") or "root"
        save(f"page_{safe}.html", r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r"/product/(industrial|board|unique|oem)/", href, re.I):
                series_links.add(urljoin(r.url, href))

    print("\nseries-ish links", len(series_links))
    for u in sorted(series_links)[:40]:
        print(" ", u)

    # parse one series table (33g)
    r = get(BASE + "/en-us/product/industrial/33g/")
    if r:
        save("series_33g.html", r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        tables = soup.find_all("table")
        print("\n33g tables", len(tables))
        for ti, t in enumerate(tables[:3]):
            rows = []
            for tr in t.find_all("tr")[:8]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            print(f"--- table {ti}")
            for row in rows:
                print(" ", row)

    # product detail
    detail = BASE + "/en-us/product/industrial/33g/dmk33gx287/"
    r = get(detail)
    if r:
        save("detail_dmk33gx287.html", r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        print("\ndetail tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:4]):
            for tr in t.find_all("tr")[:12]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print(" ", cells)
        # specs lists
        for sel in [".specs", ".product-specs", "dl", "[class*=spec]"]:
            els = soup.select(sel)
            if els:
                print("sel", sel, len(els), els[0].get_text(" ", strip=True)[:200])

    # sitemap
    for sm in [
        "/sitemap.xml",
        "/en-us/sitemap.xml",
        "/sitemap_index.xml",
        "/product-sitemap.xml",
    ]:
        r = get(BASE + sm)
        if r and "xml" in (r.headers.get("content-type") or "") or (r and r.text[:100].strip().startswith("<?xml")):
            save(f"sitemap{sm.replace('/', '_')}", r.text[:200000])
            locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
            print("sitemap locs", len(locs), sm)
            cams = [x for x in locs if re.search(r"/product/(industrial|board)/", x, re.I)]
            print("  camera locs", len(cams))
            for x in cams[:15]:
                print("   ", x)

    # camera finder API-ish
    for api in [
        "/en-us/product/camerafinder/",
        "/api/products",
        "/en-us/api/products",
    ]:
        r = get(BASE + api)
        if r:
            ct = r.headers.get("content-type", "")
            print("api", api, ct[:40], r.text[:120].replace("\n", " "))


if __name__ == "__main__":
    main()
