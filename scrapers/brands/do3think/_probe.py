import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "do3think_probe"
OUT.mkdir(parents=True, exist_ok=True)
s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/120"})

urls = [
    "https://en.do3think.com/product-category/area-scan-cameras",
    "https://en.do3think.com/product-category/area-scan-cameras/page/2",
    "https://en.do3think.com/product-category/area-scan-cameras/page/3",
    "https://en.do3think.com/product-category/area-scan-cameras/mgs-series",
    "https://en.do3think.com/product/ds2502m-area-scan-camera",
    "https://en.do3think.com/wp-json/wp/v2/product?per_page=50",
    "https://en.do3think.com/wp-json/wc/store/v1/products?per_page=50",
    "https://en.do3think.com/?wc-ajax=get_refreshed_fragments",
]

for u in urls:
    try:
        r = s.get(u, timeout=45)
    except Exception as e:
        print("ERR", u, e)
        continue
    print("====", r.status_code, u[:90], len(r.text), r.headers.get("content-type", "")[:40])
    ct = r.headers.get("content-type", "")
    if "json" in ct:
        print(r.text[:500])
        continue
    links = re.findall(r"https://en\.do3think\.com/product/[a-z0-9\-]+", r.text, re.I)
    print(" products", len(set(links)))
    for l in sorted(set(links))[:10]:
        print("  ", l)
    if "Sensor" in r.text or "Resolution" in r.text:
        print(" has Sensor/Resolution text")
    soup = BeautifulSoup(r.text, "html.parser")
    # product cards titles
    for sel in [".product", "li.product", ".woocommerce-LoopProduct-link", "h2", "h3"]:
        els = soup.select(sel)
        if els:
            print(" sel", sel, len(els), "sample", els[0].get_text(" ", strip=True)[:80])
    for tr in soup.select("table tr")[:8]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        if any(cells):
            print(" T", cells[:8])
    # attributes
    for row in soup.select(".woocommerce-product-attributes-item, .shop_attributes tr")[:15]:
        print(" A", row.get_text(" | ", strip=True)[:120])

# Chinese site series pages - try common paths
cn_urls = [
    "https://www.do3think.com/",
]
r = s.get("https://www.do3think.com/", timeout=40)
# extract series links from homepage text via playwright-saved? just search hrefs
links = re.findall(r'href="([^"]+)"', r.text)
print("cn hrefs sample", [h for h in links if "系列" in h or "product" in h or "camera" in h][:20])
