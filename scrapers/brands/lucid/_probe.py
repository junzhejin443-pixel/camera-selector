"""Probe LUCID Vision Labs site structure."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "lucid"
OUT.mkdir(parents=True, exist_ok=True)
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

URLS = [
    "https://thinklucid.com/",
    "https://thinklucid.com/products/",
    "https://thinklucid.com/area-scan-cameras/",
    "https://thinklucid.com/camera-selector/",
    "https://thinklucid.com/products/area-scan-cameras/",
    "https://thinklucid.com/phoenix/",
    "https://thinklucid.com/atlas/",
    "https://thinklucid.com/triton/",
    "https://thinklucid.com/product-finder/",
    "https://thinklucid.com/cameras/",
]


def main() -> None:
    for url in URLS:
        try:
            r = SESSION.get(url, timeout=45, allow_redirects=True)
            print("===", r.status_code, len(r.text), r.url[:90])
            soup = BeautifulSoup(r.text, "html.parser")
            title = soup.title.get_text(strip=True) if soup.title else ""
            print(" title", title[:70])
            if r.status_code != 200 or len(r.text) < 1000:
                print(r.text[:200])
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-45:]
            (OUT / f"{slug}.html").write_text(r.text, encoding="utf-8", errors="ignore")
            links = sorted(
                {
                    a.get("href", "")
                    for a in soup.find_all("a", href=True)
                    if re.search(
                        r"product|camera|atlas|phoenix|triton|helios|selector|finder",
                        a.get("href", "") + a.get_text(),
                        re.I,
                    )
                }
            )
            for L in links[:30]:
                print(" L", L[:120])
            for pat in [
                r"https?://[^\"']+api[^\"']{0,80}",
                r"/wp-json[^\"']{0,100}",
                r"__NEXT_DATA__",
                r"cameradata|productData|allProducts",
            ]:
                ms = re.findall(pat, r.text, re.I)
                if ms:
                    print(" pat", pat[:40], ms[:6])
            # script src
            for sc in soup.find_all("script", src=True):
                src = sc["src"]
                if any(k in src.lower() for k in ["camera", "product", "finder", "data"]):
                    print(" script", src[:120])
        except Exception as e:
            print("ERR", url, type(e).__name__, e)


if __name__ == "__main__":
    main()
