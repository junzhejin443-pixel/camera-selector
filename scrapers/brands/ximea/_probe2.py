"""Deeper XIMEA probe: sitemap product URLs + sample detail page."""
from __future__ import annotations

import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "ximea"
BASE = "https://www.ximea.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
)


def main() -> None:
    sm = SESSION.get(f"{BASE}/sitemap.xml", timeout=60)
    urls = re.findall(r"<loc>(https://www\.ximea\.com/products/[^<]+)</loc>", sm.text)
    urls = sorted(set(u.rstrip("/").rstrip('"').rstrip("'") for u in urls))
    print("sitemap product urls", len(urls))
    (OUT / "sitemap_products.txt").write_text("\n".join(urls), encoding="utf-8")

    # classify depth
    by_depth = Counter(u.count("/") for u in urls)
    print("depth", by_depth)

    # leaf product pages (deeper path usually)
    leaves = [u for u in urls if u.count("/") >= 6]
    families = [u for u in urls if u.count("/") == 5]
    print("leaves", len(leaves), "families", len(families))
    for u in leaves[:15]:
        print(" L", u)
    for u in families[:15]:
        print(" F", u)

    # sample a few product pages
    samples = [
        f"{BASE}/products/usb-vision-industrial/xic-sony-cmos-pregius-usb3-cameras",
        f"{BASE}/products/usb-vision-industrial/xiq-usb3-compact-cmos-cameras",
        f"{BASE}/products/usb-vision-industrial/xiq-usb3-compact-cmos-cameras/onsemi-python1300-spartan-7-usb3-mono-compact-camera",
        f"{BASE}/products/usb-vision-industrial/xic-sony-cmos-pregius-usb3-cameras/sony-imx174-usb3-color-camera",
    ]
    # pick real leaves from sitemap
    for u in leaves:
        if "xiq" in u.lower() and "python" in u.lower():
            samples.append(u)
            break
    for u in leaves:
        if "xic" in u.lower() and "imx" in u.lower():
            samples.append(u)
            break
    samples = list(dict.fromkeys(samples))[:6]

    for url in samples:
        try:
            r = SESSION.get(url, timeout=45)
            slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-60:]
            (OUT / f"detail_{slug}.html").write_text(r.text, encoding="utf-8", errors="ignore")
            soup = BeautifulSoup(r.text, "html.parser")
            title = soup.title.get_text(strip=True) if soup.title else ""
            print("\n===", r.status_code, title[:70])
            print(url)
            print(" tables", len(soup.find_all("table")))
            # model codes
            models = set(re.findall(r"\b(?:MQ|MC|CB|MX|xi)[A-Z0-9\-]{3,20}\b", r.text, re.I))
            print(" models", sorted(models)[:20])
            # specs
            text = soup.get_text("\n", strip=True)
            for line in text.splitlines():
                L = line.strip()
                if re.search(
                    r"resolution|sensor|fps|frame rate|interface|pixel|shutter|optical|megapixel|IMX|PYTHON|CMV",
                    L,
                    re.I,
                ) and len(L) < 120:
                    print(" T", L)
            for t in soup.find_all("table")[:2]:
                for tr in t.find_all("tr")[:12]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if any(cells):
                        print("  ", cells)
            # schema product
            for sc in soup.find_all("script", type="application/ld+json"):
                print(" ld+json", (sc.string or "")[:300])
            time.sleep(0.2)
        except Exception as e:
            print("fail", url, e)

    # family pages listing
    fam_urls = [u for u in urls if re.search(r"xi[cqmux]|xib|xix", u, re.I) and u.count("/") <= 5]
    print("\nfamily-ish", len(fam_urls))
    for u in fam_urls[:20]:
        print(" ", u)


if __name__ == "__main__":
    main()
