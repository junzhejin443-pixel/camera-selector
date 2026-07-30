"""Probe ARTRAY product pages (EN)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "artray"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://artray.co.jp"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
    }
)


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    seeds = [
        f"{BASE}/en/",
        f"{BASE}/en/products/",
        f"{BASE}/en/products/index.html",
        f"{BASE}/en/product/",
        f"{BASE}/en/download/product-description-cad.html",
        f"{BASE}/products/",
        f"{BASE}/",
    ]
    links: set[str] = set()
    for u in seeds:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:70]
        (OUT / f"page_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:90])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            t = a.get_text(" ", strip=True)
            if re.search(r"product|artcam|camera|series|download|usb|swir|cmos", t + full, re.I):
                if len(t) < 80:
                    print("  ", t[:50], "->", full[:110])
                links.add(full.split("#")[0])

    # common series pages from search knowledge
    extra = [
        f"{BASE}/en/products/imx-wom.html",
        f"{BASE}/en/products/rgb-ir.html",
        f"{BASE}/en/products/scmos.html",
        f"{BASE}/en/products/130swir.html",
        f"{BASE}/en/products/487uv.html",
        f"{BASE}/en/products/hd3.html",
        f"{BASE}/en/products/usb3.html",
        f"{BASE}/en/products/usb20.html",
        f"{BASE}/en/products/cameralink.html",
        f"{BASE}/en/products/gige.html",
    ]
    for u in extra:
        r = get(u)
        if not r:
            continue
        safe = u.rstrip("/").split("/")[-1]
        (OUT / f"series_{safe}").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", u)
        print(" title", soup.title.get_text(strip=True) if soup.title else None)
        print(" tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:3]):
            for tr in t.find_all("tr")[:10]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print("  T", cells[:10])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            if re.search(r"products/|artcam", full, re.I):
                links.add(full.split("#")[0])

    # download manuals page - product list
    r = get(f"{BASE}/en/download/product-description-cad.html")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        models = re.findall(r"ARTCAM[-A-Z0-9]+", r.text, re.I)
        print("manuals models", len(set(models)), sorted(set(models))[:40])
        (OUT / "models_from_download.json").write_text(
            json.dumps(sorted(set(models)), indent=2), encoding="utf-8"
        )

    product_pages = sorted(
        u
        for u in links
        if re.search(r"/en/products/[^/]+\.html", u)
        and "index" not in u
        and "download" not in u
    )
    print("PRODUCT PAGES", len(product_pages))
    for u in product_pages:
        print(" ", u)
    (OUT / "product_pages.json").write_text(
        json.dumps(product_pages, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
