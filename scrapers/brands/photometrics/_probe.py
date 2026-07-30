"""Probe Teledyne Photometrics product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "photometrics"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.photometrics.com"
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
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:120]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    seeds = [
        f"{BASE}/",
        f"{BASE}/products",
        f"{BASE}/products/",
        f"{BASE}/en/products",
        f"{BASE}/cameras",
        f"{BASE}/scientific-cameras",
        f"{BASE}/scmos",
        f"{BASE}/product-category/cameras",
        f"{BASE}/product-category/scmos-cameras",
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
            if re.search(
                r"product|camera|kinetix|prime|iris|retiga|evolve|quant|scmos|ccd|emccd",
                t + full,
                re.I,
            ):
                if len(t) < 70:
                    print("  ", t[:45], "->", full[:110])
                links.add(full.split("#")[0].split("?")[0])

    # try sitemap
    for sm in [f"{BASE}/sitemap.xml", f"{BASE}/sitemap_index.xml", f"{BASE}/product-sitemap.xml"]:
        r = get(sm)
        if not r:
            continue
        (OUT / "sitemap_sample.xml").write_bytes(r.content[:200000])
        locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
        print("sitemap locs", len(locs))
        cams = [x for x in locs if re.search(r"camera|product|kinetix|prime|iris|retiga", x, re.I)]
        print(" cam-like", len(cams))
        for x in cams[:40]:
            print("  ", x)
            links.add(x.rstrip("/"))

    productish = sorted(
        u
        for u in links
        if re.search(r"photometrics\.com", u, re.I)
        and re.search(r"product|camera|kinetix|prime|iris|retiga|evolve", u, re.I)
        and not re.search(r"blog|news|support|about|contact|career", u, re.I)
    )
    print("PRODUCTISH", len(productish))
    for u in productish[:50]:
        print(" ", u)
    (OUT / "links.json").write_text(json.dumps(productish, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
