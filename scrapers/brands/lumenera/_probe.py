"""Probe Teledyne Lumenera product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "lumenera"
OUT.mkdir(parents=True, exist_ok=True)
BASES = [
    "https://www.teledynevisionsolutions.com",
    "https://www.teledynedalsa.com",
    "https://www.lumenera.com",
]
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


def get(url: str, timeout: int = 50) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url[:120]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="replace")


def main() -> None:
    urls = [
        "https://www.teledynevisionsolutions.com/company/about-teledyne-vision-solutions/teledyne-lumenera/",
        "https://www.teledynevisionsolutions.com/products/lt-series-usb3/",
        "https://www.teledynevisionsolutions.com/products/lt-series-board-level/",
        "https://www.teledynevisionsolutions.com/products/lt-series-usb3?vertical=machine+vision&segment=iis",
        "https://www.teledynevisionsolutions.com/products/",
        "https://www.teledynedalsa.com/en/products/imaging/cameras/lumenera-lt/",
        "https://www.lumenera.com/",
        "https://www.lumenera.com/industrial.html",
        "https://www.lumenera.com/products/industrial-cameras.html",
    ]
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:90]
        save(f"page_{safe}.html", r.text[:600000])

    # LT series page deep parse
    for u in [
        "https://www.teledynevisionsolutions.com/products/lt-series-usb3/",
        "https://www.teledynevisionsolutions.com/products/lt-series-board-level/",
    ]:
        r = get(u)
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", u)
        print("title", soup.title.get_text(strip=True) if soup.title else None)
        print("tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:4]):
            rows = []
            for tr in t.find_all("tr")[:15]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            print(f" table {ti} n={len(t.find_all('tr'))}")
            for row in rows[:12]:
                print("  ", row)
        # model patterns Lt-M / Lt-C
        text = soup.get_text(" ", strip=True)
        mods = sorted(set(re.findall(r"\bLt-[MC]\d{3,5}\b", text, re.I)))
        print(" models", len(mods), mods[:30])
        links = sorted(
            {
                urljoin(r.url, a["href"])
                for a in soup.find_all("a", href=True)
                if re.search(r"lt-|lumenera|product", a["href"], re.I)
            }
        )
        print(" links", len(links))
        for x in links[:25]:
            print(" ", x)

    # sitemap
    for sm in [
        "https://www.teledynevisionsolutions.com/sitemap.xml",
        "https://www.teledynevisionsolutions.com/sitemap_index.xml",
        "https://www.lumenera.com/sitemap.xml",
    ]:
        r = get(sm)
        if not r:
            continue
        locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
        print("sitemap", sm, len(locs))
        cams = [x for x in locs if re.search(r"lumen|lt-series|lt-", x, re.I)]
        print("  cam-ish", len(cams))
        for x in cams[:30]:
            print("  ", x)


if __name__ == "__main__":
    main()
