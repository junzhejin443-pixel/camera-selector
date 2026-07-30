"""Probe Andor Oxford Instruments camera product pages."""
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
    hubs = [
        f"{BASE}/",
        f"{BASE}/products/scmos-cameras",
        f"{BASE}/products/scmos-camera-series/",
        f"{BASE}/products/scmos-for-life-science",
        f"{BASE}/products/scmos-for-physical-science-and-astronomy",
        f"{BASE}/products/ixon-emccd-cameras-for-life-science",
        f"{BASE}/products/emccd-cameras-for-physical-science",
        f"{BASE}/products/ikon-ccd-cameras-for-long-exposure",
        f"{BASE}/products/ikon-slow-scan-cameras-for-physical-science",
        f"{BASE}/products/istar-intensified-cameras",
        f"{BASE}/products/nir-swir-cameras",
        f"{BASE}/products/swir-cameras-for-physical-science-and-astronomy",
        f"{BASE}/microscope-cameras",
        f"{BASE}/products/scientific-cameras-for-oem",
    ]
    product_urls: set[str] = set()
    for u in hubs:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[-60:]
        (OUT / f"hub_{safe}.html").write_text(r.text[:600000], encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"]).split("?")[0].rstrip("/")
            t = a.get_text(" ", strip=True)
            if re.search(
                r"/products/(scmos|emccd|ikon|istar|sona|zyla|neo|marana|balor|ixon|"
                r"newton|idus|shamrock|cb2|c-red|cred|apogee|srrf)",
                full,
                re.I,
            ) or re.search(
                r"sona|zyla|neo|marana|balor|ixon|ikon|istar|newton|idus|cb2|c-red|sCMOS",
                t + full,
                re.I,
            ):
                if "/learning/" in full or "/support/" in full:
                    continue
                product_urls.add(full)
                if len(t) < 55 and t:
                    print("  ", t[:50], "->", full[:100])

    cleaned = sorted(product_urls)
    print("PRODUCT URLS", len(cleaned))
    for u in cleaned:
        print(" ", u)
    (OUT / "product_urls.json").write_text(json.dumps(cleaned, indent=2), encoding="utf-8")

    # sample product pages known
    samples = [
        f"{BASE}/products/scmos-camera-series/marana-scmos",
        f"{BASE}/products/scmos-camera-series/cb2-scmos-series",
        f"{BASE}/products/scmos-camera-series/sona-scmos",
        f"{BASE}/products/scmos-camera-series/zyla-scmos",
        f"{BASE}/products/scmos-camera-series/neo-scmos",
        f"{BASE}/products/ixon-emccd-cameras-for-life-science/ixon-ultra",
        f"{BASE}/products/ikon-ccd-cameras-for-long-exposure/ikon-m",
    ]
    for u in samples:
        r = get(u)
        if not r:
            continue
        slug = u.rstrip("/").split("/")[-1]
        (OUT / f"detail_{slug}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", slug, "tables", len(soup.find_all("table")))
        print("title", (soup.title.get_text(strip=True) if soup.title else "")[:70])
        for ti, t in enumerate(soup.find_all("table")[:3]):
            for tr in t.find_all("tr")[:12]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print("  T", cells[:8])
        text = soup.get_text("\n", strip=True)
        for pat in [
            r"Resolution[^\n]{0,60}",
            r"Pixel size[^\n]{0,40}",
            r"Frame rate[^\n]{0,50}",
            r"Sensor[^\n]{0,60}",
            r"Interface[^\n]{0,50}",
            r"QE[^\n]{0,40}",
        ]:
            m = re.search(pat, text, re.I)
            if m:
                print(" hit", m.group(0)[:90])


if __name__ == "__main__":
    main()
