"""Probe Allied Vision hosted SVS series (exo/fxo/hr/shr)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "svs"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.alliedvision.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    series = [
        f"{BASE}/en/products/area-scan-cameras/exo",
        f"{BASE}/en/products/area-scan-cameras/fxo",
        f"{BASE}/en/products/area-scan-cameras/hr",
        f"{BASE}/en/products/area-scan-cameras/shr",
        f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan",
    ]
    all_details: set[str] = set()
    for u in series:
        r = get(u)
        if not r:
            continue
        safe = u.rstrip("/").split("/")[-1]
        (OUT / f"series_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            full = urljoin(r.url, href)
            if re.search(r"area-scan-cameras/(exo|fxo|hr|shr)/", full, re.I):
                links.append(full)
                # leaf product?
                if re.search(r"/(exo|fxo|hr|shr)/[^/?#]+", full) and full.count("/") >= 7:
                    all_details.add(full.split("?")[0])
        print(" links", len(set(links)))
        for x in sorted(set(links))[:20]:
            print("  ", x)
        # tables
        print(" tables", len(soup.find_all("table")))
        # json ld / data
        for sc in soup.find_all("script"):
            t = sc.string or ""
            if "IMX" in t or "resolution" in t.lower() and len(t) > 300:
                mods = re.findall(r"\b(?:exo|fxo|hr|shr)[A-Za-z0-9]+\b", t, re.I)
                if mods:
                    print("  script models", len(set(mods)), list(sorted(set(mods)))[:12])

    # camera selector may be JS; try API-ish
    for api in [
        f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan",
        f"{BASE}/api/cameras",
        f"{BASE}/en/api/cameras",
    ]:
        r = get(api)
        if r and "json" in (r.headers.get("content-type") or ""):
            print("JSON", api, r.text[:200])

    # try sitemap
    r = get(f"{BASE}/sitemap.xml")
    if r:
        locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
        print("sitemap locs", len(locs))
        for x in locs[:20]:
            print(" ", x)
        cams = [x for x in locs if re.search(r"exo|fxo|/hr|/shr|area-scan", x, re.I)]
        print("cam-ish", len(cams))
        for x in cams[:30]:
            print(" ", x)

    # sample product list from series pages: look for view/ IDs
    r = get(f"{BASE}/en/products/area-scan-cameras/shr")
    if r:
        ids = re.findall(r"/view/(\d+)", r.text)
        print("shr view ids", len(set(ids)), list(sorted(set(ids)))[:20])
        # product names
        names = re.findall(r"\bshr\d+[A-Za-z0-9]+\b", r.text, re.I)
        print("shr names", len(set(names)), list(sorted(set(names)))[:20])

    r = get(f"{BASE}/en/products/area-scan-cameras/exo")
    if r:
        names = re.findall(r"\bexo\d+[A-Za-z0-9]+\b", r.text, re.I)
        print("exo names", len(set(names)), list(sorted(set(names)))[:25])
        views = re.findall(r'href="([^"]*area-scan-cameras/exo[^"]*)"', r.text)
        print("exo hrefs", len(set(views)))
        for x in sorted(set(views))[:15]:
            print(" ", x)

    # detail already works for view/1966
    r = get(f"{BASE}/en/products/area-scan-cameras/shr/view/1966")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        kv = {}
        for table in soup.find_all("table"):
            for tr in table.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if len(cells) >= 2:
                    kv[cells[0].rstrip(":").lower()] = cells[1]
        print("detail kv sample", {k: kv[k] for k in list(kv)[:15]})


if __name__ == "__main__":
    main()
