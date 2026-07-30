"""Deep-probe Hamamatsu TDI / line-scan camera product listings."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "hamamatsu"
BASE = "https://www.hamamatsu.com"

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

CATS = [
    "/eu/en/product/cameras/tdi-cameras.html",
    "/eu/en/product/cameras/board-level-tdi-cameras.html",
    "/eu/en/product/cameras/x-ray-line-scan-cameras.html",
    "/eu/en/product/cameras/x-ray-tdi-cameras.html",
    "/jp/en/product/cameras/tdi-cameras.html",
    "/us/en/product/cameras/tdi-cameras.html",
]


def main() -> None:
    products: dict[str, str] = {}
    for path in CATS:
        url = BASE + path
        r = S.get(url, timeout=50)
        print(f"\n=== {path} {r.status_code} {len(r.content)}")
        if r.status_code != 200:
            continue
        safe = path.strip("/").replace("/", "_")
        (OUT / f"cat_{safe}").write_text(r.text[:600000], encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        # product cards / links with Cxxxx model codes
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            h = urljoin(r.url, a["href"])
            if re.search(r"/product/cameras/|C\d{4}", h + t, re.I):
                if re.search(r"C\d{4}|TDI|line|scan|camera", t + h, re.I) and len(t) < 80:
                    if "tdi" in h.lower() or "line-scan" in h.lower() or re.search(r"C\d{4}", t):
                        print(f"  [{t[:55]}] {h[:120]}")
                        if re.search(r"C\d{4}", t + h):
                            products[h.split("?")[0]] = t
        # tables
        for i, tb in enumerate(soup.find_all("table")[:3]):
            rows = []
            for tr in tb.find_all("tr")[:8]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            if rows:
                print(f"  TABLE {i}:")
                for row in rows[:6]:
                    print("   ", row)

    print("\nproduct urls", len(products))
    (OUT / "product_urls.json").write_text(
        json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # open a few product pages
    for url in list(products.keys())[:5]:
        r = S.get(url, timeout=50)
        print(f"\nDETAIL {r.status_code} {url[:100]}")
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:90])
        # specs
        for tr in soup.find_all("tr")[:25]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2 and re.search(
                r"resolution|pixel|line|rate|interface|sensor|type|model|size",
                " ".join(cells),
                re.I,
            ):
                print("  ", cells[:4])
        text = soup.get_text("\n", strip=True)
        for line in text.splitlines():
            if re.search(
                r"resolution|line rate|pixel size|interface|TDI stage|pixels",
                line,
                re.I,
            ) and len(line) < 120:
                print("  SPEC:", line)


if __name__ == "__main__":
    main()
