"""Probe photonfocus.com industrial camera product tables."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "photonfocus_probe"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.photonfocus.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    }
)

URLS = [
    f"{BASE}/products/industrial-cameras/",
    f"{BASE}/products/industrial-cameras/compact-industrial-cameras/",
    f"{BASE}/products/industrial-cameras/high-dynamic-range-cameras/",
    f"{BASE}/products/industrial-cameras/high-speed-cameras/",
    f"{BASE}/products/industrial-cameras/high-resolution-cameras/",
    f"{BASE}/products/industrial-cameras/standard-cameras-for-industrial-imaging/",
    f"{BASE}/products/industrial-cameras/spectral-cameras/",
    f"{BASE}/products/industrial-cameras/3d-laser-triangulation/",
    f"{BASE}/products/camerafinder/",
    f"{BASE}/products/oem-camera-modules-and-industrial-cameras/",
]


def main() -> None:
    all_models: set[str] = set()
    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=45, allow_redirects=True)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.content), r.url[:100])
        name = re.sub(r"[^\w]+", "_", u)[-60:]
        (OUT / f"p_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:80])
        tables = soup.find_all("table")
        print("tables", len(tables))
        for i, t in enumerate(tables[:3]):
            rows = t.find_all("tr")
            print(f" t{i} rows={len(rows)}")
            if rows:
                print("  h", [c.get_text(" ", strip=True)[:28] for c in rows[0].find_all(["th", "td"])][:10])
            if len(rows) > 1:
                print("  r1", [c.get_text(" ", strip=True)[:28] for c in rows[1].find_all(["th", "td"])][:10])
        models = set(re.findall(r"\b(?:MV|OEM|HD)\d?[-_][A-Z0-9x\-]+", r.text, re.I))
        print("models", len(models), list(models)[:12])
        all_models |= models
        # product links
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r"/camera/|MV\d|camerafinder", href, re.I):
                links.append((a.get_text(" ", strip=True)[:40], href[:110]))
        print("product links", len(links))
        for t, h in links[:12]:
            print(" ", t, "->", h)
        for pat in [r"/api/[^\s\"']+", r"typo3[^\s\"']*", r"eID=[^\s\"']+", r"ajax[^\s\"']*"]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat, hits[:8])

    print("\nTOTAL unique model tokens", len(all_models))


if __name__ == "__main__":
    main()
