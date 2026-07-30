"""Probe Excelitas PCO camera categories and product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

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

CATS = [
    "scientific-cameras",
    "high-speed-cameras",
    "industrial-cameras",
    "intensified-cameras",
]


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=55, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    product_urls: set[str] = set()
    for cat in CATS:
        url = f"{BASE}/product-category/{cat}"
        r = get(url)
        if not r:
            continue
        (OUT / f"cat_{cat}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        print(" tables", len(soup.find_all("table")))
        for a in soup.find_all("a", href=True):
            href = a["href"]
            full = urljoin(r.url, href)
            if re.search(r"/product/pco", full, re.I) and "category" not in full:
                product_urls.add(full.split("?")[0].rstrip("/") + "/")
        # also any product links
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            if "/product/" in full and "category" not in full and "pco" in full.lower():
                product_urls.add(full.split("?")[0].rstrip("/") + "/")
        # pagination?
        for a in soup.find_all("a", href=True):
            if "page=" in a["href"] or "page/" in a["href"]:
                print("  page link", a["href"])

    print("\nproduct urls", len(product_urls))
    for u in sorted(product_urls)[:40]:
        print(" ", u)

    # sample product detail
    samples = sorted(product_urls)[:3]
    if not samples:
        samples = [
            f"{BASE}/product/pcoedge-10-bi-clhs-scmos-camera/",
            f"{BASE}/product/pcodimax-36-st-high-speed-camera/",
            f"{BASE}/product/pcopixelfly-26-clhs-scmos-camera/",
        ]
    for u in samples:
        r = get(u)
        if not r:
            continue
        safe = u.rstrip("/").split("/")[-1][:60]
        (OUT / f"detail_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", safe)
        print("title", soup.title.get_text(strip=True) if soup.title else None)
        print("tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:4]):
            for tr in t.find_all("tr")[:15]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print(" ", cells)
        # key fields in text
        text = soup.get_text("\n", strip=True)
        for pat in [
            r"Resolution[^\n]{0,50}",
            r"Frame rate[^\n]{0,50}",
            r"Sensor[^\n]{0,60}",
            r"Pixel[^\n]{0,40}",
            r"Interface[^\n]{0,50}",
            r"Shutter[^\n]{0,40}",
        ]:
            m = re.search(pat, text, re.I)
            if m:
                print(" hit", m.group(0)[:90])
        # json-ld
        for sc in soup.find_all("script", type="application/ld+json"):
            try:
                d = json.loads(sc.string or "")
                print(" ld", d.get("@type") if isinstance(d, dict) else type(d))
            except Exception:
                pass

    # sitemap
    for sm in [
        f"{BASE}/sitemap.xml",
        f"{BASE}/sitemap_index.xml",
        f"{BASE}/product-sitemap.xml",
    ]:
        r = get(sm)
        if not r:
            continue
        locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
        print("sitemap", sm, len(locs))
        cams = [x for x in locs if re.search(r"/product/pco", x, re.I)]
        print("  pco products", len(cams))
        for x in cams[:30]:
            print("  ", x)
            product_urls.add(x.rstrip("/") + "/")

    (OUT / "product_urls.json").write_text(
        json.dumps(sorted(product_urls), indent=2), encoding="utf-8"
    )
    print("TOTAL products", len(product_urls))


if __name__ == "__main__":
    main()
