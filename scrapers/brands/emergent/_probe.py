"""Probe Emergent Vision Technologies product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "emergent"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://emergentvisiontec.com"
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


def get(url: str, timeout: int = 55) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="replace")


def main() -> None:
    urls = [
        f"{BASE}/",
        f"{BASE}/area-scan-cameras/",
        f"{BASE}/products/",
        f"{BASE}/products/eros-he-10gige-cameras-rdma-area-scan/",
        f"{BASE}/products/bolt-hb-25gige-cameras-rdma-area-scan/",
        f"{BASE}/products/zenith-hz-100gige-cameras-rdma-area-scan/",
        f"{BASE}/tech-portal/high-speed-gigevision-area-scan-line-scan-tdi-camera-selector/",
        f"{BASE}/sitemap.xml",
        f"{BASE}/sitemap_index.xml",
        f"{BASE}/wp-sitemap.xml",
        f"{BASE}/product-sitemap.xml",
        f"{BASE}/wp-json/",
        f"{BASE}/wp-json/wp/v2/product",
        f"{BASE}/wp-json/wp/v2/products",
        f"{BASE}/wp-json/wp/v2/pages?per_page=20",
    ]
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u.replace(BASE, ""))[:80]
        save(f"page{safe or '_home'}.html", r.text[:500000])
        if "json" in (r.headers.get("content-type") or "") or r.text[:1] in "{[":
            try:
                data = r.json()
                save(f"api{safe}.json", json.dumps(data, indent=2)[:300000])
                if isinstance(data, list):
                    print("  list", len(data))
                elif isinstance(data, dict):
                    print("  keys", list(data.keys())[:15])
            except Exception:
                pass
        if "xml" in u or r.text.lstrip().startswith("<?xml"):
            locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
            print("  locs", len(locs))
            for x in locs[:20]:
                print("   ", x)
            cams = [x for x in locs if re.search(r"product|camera|area|eros|bolt|zenith|hr-|ht-|he-|hb-|hz-", x, re.I)]
            print("  cam-ish", len(cams))

    # area scan page links
    r = get(f"{BASE}/area-scan-cameras/")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        links = sorted(
            {
                urljoin(r.url, a["href"])
                for a in soup.find_all("a", href=True)
                if re.search(r"/products?/|/camera", a["href"], re.I)
            }
        )
        print("\narea-scan product links", len(links))
        for x in links[:40]:
            print(" ", x)

        tables = soup.find_all("table")
        print("tables", len(tables))
        for ti, t in enumerate(tables[:3]):
            print("--- table", ti)
            for tr in t.find_all("tr")[:8]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print(" ", cells)

    # sample series page
    for series in [
        f"{BASE}/products/eros-he-10gige-cameras-rdma-area-scan/",
        f"{BASE}/products/bolt-hb-25gige-cameras-rdma-area-scan/",
    ]:
        r = get(series)
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", series)
        print("tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:2]):
            for tr in t.find_all("tr")[:10]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print(" ", cells)
        # model-like
        text = soup.get_text(" ", strip=True)
        models = sorted(set(re.findall(r"\b(?:HE|HB|HZ|HR|HT|HS)-\d{3,5}[A-Z]?\b", text, re.I)))
        print("models sample", models[:20])
        # product cards
        for a in soup.find_all("a", href=True)[:5]:
            pass
        prods = [
            urljoin(r.url, a["href"])
            for a in soup.find_all("a", href=True)
            if re.search(r"/products?/[^/]+/?$", a["href"]) and a["href"].count("/") >= 2
        ]
        print("subproduct links", len(set(prods)))
        for x in sorted(set(prods))[:15]:
            print(" ", x)


if __name__ == "__main__":
    main()
