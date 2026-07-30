"""Discover all Excelitas PCO product URLs."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pco"
BASE = "https://www.excelitas.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def main() -> None:
    # re-fetch sitemap
    r = SESSION.get(f"{BASE}/sitemap.xml", timeout=60)
    print("sitemap status", r.status_code, "len", len(r.content), "ct", r.headers.get("content-type"))
    (OUT / "sitemap.xml").write_bytes(r.content)
    text = r.text
    print(text[:800])
    locs = re.findall(r"<loc>([^<]+)</loc>", text)
    print("locs", len(locs))
    # if index, follow
    if "sitemapindex" in text.lower() or (locs and all("sitemap" in x.lower() for x in locs[:5])):
        print("index sitemaps", locs[:20])
        all_locs = []
        for sm in locs:
            rr = SESSION.get(sm, timeout=60)
            print(" ", sm, rr.status_code, len(rr.content))
            all_locs.extend(re.findall(r"<loc>([^<]+)</loc>", rr.text))
        locs = all_locs
        print("total locs", len(locs))

    pco = sorted({x for x in locs if re.search(r"/product/pco|/product/.*pco", x, re.I)})
    print("pco product locs", len(pco))
    for x in pco:
        print(" ", x)

    # scrape category pages with more depth - views
    product_urls = set(pco)
    for cat in [
        "scientific-cameras",
        "high-speed-cameras",
        "industrial-cameras",
        "intensified-cameras",
        "pco",
    ]:
        for page in range(0, 5):
            url = f"{BASE}/product-category/{cat}"
            if page:
                url += f"?page={page}"
            r = SESSION.get(url, timeout=50)
            if r.status_code != 200:
                break
            found = re.findall(r'href="(/product/pco[^"?#]+|/product/[^"?#]*pco[^"?#]*)"', r.text, re.I)
            found += re.findall(r'href="(https://www\.excelitas\.com/product/pco[^"?#]+)"', r.text, re.I)
            print(cat, "page", page, "found", len(found), "status", r.status_code, "len", len(r.content))
            for h in found:
                if h.startswith("http"):
                    product_urls.add(h.rstrip("/") + "/")
                else:
                    product_urls.add(BASE + h.rstrip("/") + "/")
            if page == 0 and not found:
                # try broader product links
                found2 = re.findall(r'href="(/product/[^"?#]+)"', r.text)
                pco2 = [x for x in found2 if "pco" in x.lower()]
                print("  broader pco", len(pco2), pco2[:10])
                for h in pco2:
                    product_urls.add(BASE + h.rstrip("/") + "/")

    # from PCO landing page HTML
    r = SESSION.get(f"{BASE}/product-category/pco?referer=pco", timeout=50)
    found = re.findall(r'href="([^"]*product/pco[^"]*)"', r.text, re.I)
    print("landing pco hrefs", len(found))
    for h in found:
        if h.startswith("http"):
            product_urls.add(h.split("?")[0].rstrip("/") + "/")
        else:
            product_urls.add(urljoin_safe(h))

    # also search edge panda etc without pco prefix in path
    r = SESSION.get(f"{BASE}/product-category/scientific-cameras", timeout=50)
    for m in re.finditer(r'href="(/product/[^"]+)"', r.text):
        h = m.group(1)
        if re.search(r"edge|panda|pixelfly|dimax|dicam|ultraviolet|pco", h, re.I):
            product_urls.add(BASE + h.split("?")[0].rstrip("/") + "/")
            print(" sci", h)

    # filter non-cameras
    cleaned = []
    for u in sorted(product_urls):
        if re.search(r"software|accessories|support|adapter|scheimpflug|online-tools|hsr", u, re.I):
            continue
        cleaned.append(u)
    print("CLEANED", len(cleaned))
    for u in cleaned:
        print(" ", u)
    (OUT / "product_urls.json").write_text(json.dumps(cleaned, indent=2), encoding="utf-8")

    # parse one edge product for full kv
    for u in cleaned:
        if "edge" in u or "panda" in u:
            r = SESSION.get(u, timeout=50)
            soup = BeautifulSoup(r.text, "html.parser")
            print("\nDETAIL", u)
            for table in soup.find_all("table")[:3]:
                for tr in table.find_all("tr")[:20]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if len(cells) >= 2:
                        print(" ", cells[0], "=>", cells[1][:80])
            break


def urljoin_safe(h: str) -> str:
    if h.startswith("http"):
        return h.split("?")[0].rstrip("/") + "/"
    return BASE + h.split("?")[0].rstrip("/") + "/"


if __name__ == "__main__":
    main()
