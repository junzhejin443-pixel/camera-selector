"""Probe Teledyne Photometrics scientific cameras listing."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "photometrics"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.teledynevisionsolutions.com"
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


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=55, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:130]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    urls = [
        f"{BASE}/categories/cameras/scientific-cameras/",
        f"{BASE}/categories/cameras/microscopy-cameras/",
        f"{BASE}/categories/cameras/spectroscopy-cameras/",
        f"{BASE}/brands/teledyne-photometrics/",
        f"{BASE}/brands/photometrics/",
        f"{BASE}/company/about-teledyne-vision-solutions/teledyne-photometrics/",
        "https://www.photometrics.com/products",
        "https://www.photometrics.com/products/",
    ]
    products: set[str] = set()
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[-60:]
        (OUT / f"cat_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        print(" tables", len(soup.find_all("table")))
        # product cards
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"]).split("?")[0].rstrip("/")
            t = a.get_text(" ", strip=True)
            if re.search(r"/products/|/product/|/en-us/products", full, re.I):
                if re.search(
                    r"kinetix|prime|iris|retiga|evolve|quant|coolsnap|cascade|delta|bsi|scmos|camera",
                    t + full,
                    re.I,
                ):
                    products.add(full)
                    if len(t) < 60:
                        print("  prod", t[:40], "->", full[:100])
        # JSON embedded
        for m in re.finditer(r'"url"\s*:\s*"([^"]+)"', r.text):
            if "product" in m.group(1).lower():
                products.add(urljoin(r.url, m.group(1)))
        # brand filter query
        if "photometrics" in r.text.lower():
            print("  has photometrics text")

    # search API-ish
    for q in ["Kinetix", "Prime BSI", "Retiga", "Iris", "Photometrics"]:
        for u in [
            f"{BASE}/search?q={q}",
            f"{BASE}/search/?query={q}",
            f"https://www.photometrics.com/search?q={q}",
        ]:
            r = get(u)
            if not r or "Just a moment" in r.text:
                continue
            found = re.findall(r'href="([^"]*(?:product|kinetix|prime|retiga|iris)[^"]*)"', r.text, re.I)
            print(f"search {q} {u[:50]} hits {len(found)}")
            for h in found[:15]:
                full = urljoin(r.url, h).split("?")[0]
                products.add(full)
                print("  ", full[:110])

    # known product name guesses from market knowledge
    guesses = [
        "https://www.teledynevisionsolutions.com/products/kinetix/",
        "https://www.teledynevisionsolutions.com/products/kinetix22/",
        "https://www.teledynevisionsolutions.com/products/prime-bsi/",
        "https://www.teledynevisionsolutions.com/products/prime-bsi-express/",
        "https://www.teledynevisionsolutions.com/products/prime-95b/",
        "https://www.teledynevisionsolutions.com/products/iris-15/",
        "https://www.teledynevisionsolutions.com/products/iris-9/",
        "https://www.teledynevisionsolutions.com/products/retiga-e7/",
        "https://www.photometrics.com/products/scmos-cameras/kinetix",
        "https://www.photometrics.com/products/scmos-cameras/prime-bsi",
    ]
    for u in guesses:
        r = get(u)
        if r and r.status_code == 200 and "not found" not in (r.text[:500].lower()):
            products.add(r.url.rstrip("/"))
            soup = BeautifulSoup(r.text, "html.parser")
            print("GUESS OK", r.url[:100], "title", (soup.title.get_text(strip=True) if soup.title else "")[:60])
            print(" tables", len(soup.find_all("table")))
            for ti, t in enumerate(soup.find_all("table")[:2]):
                for tr in t.find_all("tr")[:8]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if any(cells):
                        print("  ", cells[:6])

    cleaned = sorted(p for p in products if "teledyne" in p.lower() or "photometrics" in p.lower())
    print("TOTAL", len(cleaned))
    for u in cleaned:
        print(" ", u)
    (OUT / "product_urls.json").write_text(json.dumps(cleaned, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
