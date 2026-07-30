"""Discover Andor leaf product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "andor"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://andor.oxinst.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

LEAF_RE = re.compile(
    r"/products/(?:scmos-camera-series|ixon-emccd-camera-series|ikon-ccd-camera-series|"
    r"intensified-camera-series|spectroscopy-camera-series|swir-camera-series|"
    r"first-light|newton|idus|c-red|cred)/[a-z0-9\-]+",
    re.I,
)
SKIP = re.compile(r"learning|support|training|news|application|comparison|resources", re.I)


def get(url: str):
    try:
        r = SESSION.get(url, timeout=55, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:110]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    hubs = [
        f"{BASE}/products/scmos-cameras",
        f"{BASE}/products/scmos-camera-series",
        f"{BASE}/products/scmos-for-life-science",
        f"{BASE}/products/scmos-for-physical-science-and-astronomy",
        f"{BASE}/products/ixon-emccd-cameras-for-life-science",
        f"{BASE}/products/emccd-cameras-for-physical-science",
        f"{BASE}/products/ikon-ccd-cameras-for-long-exposure",
        f"{BASE}/products/ikon-slow-scan-cameras-for-physical-science",
        f"{BASE}/products/istar-intensified-cameras",
        f"{BASE}/products/nir-swir-cameras",
        f"{BASE}/products/swir-cameras-for-physical-science-and-astronomy",
        f"{BASE}/products/cameras-for-uv-to-nir-and-swir-spectroscopy",
        f"{BASE}/support/",
        f"{BASE}/microscope-cameras",
    ]
    # seed known product pages
    seeds = [
        f"{BASE}/products/scmos-camera-series/marana-scmos",
        f"{BASE}/products/scmos-camera-series/marana-x-scmos",
        f"{BASE}/products/scmos-camera-series/cb2-scmos-series",
        f"{BASE}/products/scmos-camera-series/sona-scmos",
        f"{BASE}/products/scmos-camera-series/zl41-cell-scmos",
        f"{BASE}/products/scmos-camera-series/zl41-wave-scmos",
        f"{BASE}/products/scmos-camera-series/zyla-hf-scmos",
        f"{BASE}/products/scmos-camera-series/balor-scmos",
        f"{BASE}/products/ixon-emccd-camera-series/ixon-ultra-888",
        f"{BASE}/products/ixon-emccd-camera-series/ixon-ultra-897",
        f"{BASE}/products/ixon-emccd-camera-series/ixon-blue-888-emccd",
        f"{BASE}/products/ixon-emccd-camera-series/ixon-blue-897-emccd",
        f"{BASE}/products/ixon-emccd-camera-series/ixon-life-888",
        f"{BASE}/products/ixon-emccd-camera-series/ixon-life-897",
        f"{BASE}/products/intensified-camera-series/istar-scmos",
        f"{BASE}/products/intensified-camera-series/istar-340t",
        f"{BASE}/products/intensified-camera-series/istar-334t",
        f"{BASE}/products/intensified-camera-series/istar-320t",
    ]
    found: set[str] = set(seeds)

    for u in hubs:
        r = get(u)
        if not r:
            continue
        for m in re.finditer(r'href="([^"]+)"', r.text):
            full = urljoin(r.url, m.group(1)).split("?")[0].split("#")[0]
            if SKIP.search(full):
                continue
            if LEAF_RE.search(full) or re.search(
                r"/products/scmos-camera-series/[a-z0-9\-]+|"
                r"/products/ixon-emccd-camera-series/[a-z0-9\-]+|"
                r"/products/intensified-camera-series/[a-z0-9\-]+|"
                r"/products/ikon[^\"']+/[a-z0-9\-]+",
                full,
                re.I,
            ):
                # skip category hubs without leaf
                path = full.rstrip("/").split("/")[-1]
                if path in {
                    "scmos-camera-series",
                    "ixon-emccd-camera-series",
                    "intensified-camera-series",
                    "scmos-cameras",
                }:
                    continue
                if full.startswith("http") and "andor.oxinst.com" in full:
                    found.add(full.rstrip("/"))

        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            href = urljoin(r.url, a["href"]).split("?")[0].split("#")[0]
            if re.search(
                r"Sona|Marana|ZL41|Zyla|CB2|iXon|iKon|iStar|Balor|Newton|iDus|C-RED|C RED",
                t,
                re.I,
            ):
                if "/products/" in href and "andor.oxinst.com" in href and not SKIP.search(href):
                    path = href.rstrip("/").split("/")[-1]
                    if len(path) > 3 and path.count("-") >= 0:
                        found.add(href.rstrip("/"))

    # support product names - try URL guesses
    r = get(f"{BASE}/support/")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        for o in soup.find_all("option"):
            t = o.get_text(" ", strip=True)
            if not t or "select" in t.lower():
                continue
            print("OPT", t)

    cleaned = sorted(found)
    print("FOUND", len(cleaned))
    for u in cleaned:
        print(" ", u)
    (OUT / "product_urls.json").write_text(json.dumps(cleaned, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
