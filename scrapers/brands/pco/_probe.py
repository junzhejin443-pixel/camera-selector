"""Probe PCO / Excelitas camera product pages."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pco"
OUT.mkdir(parents=True, exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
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
        "https://www.pco.de/",
        "https://www.pco.de/en/",
        "https://www.pco.de/en/products/",
        "https://www.pco.de/en/scientific-cameras/",
        "https://www.pco.de/en/cameras/",
        "https://www.excelitas.com/",
        "https://www.excelitas.com/product-category/cameras",
        "https://www.excelitas.com/product-category/pco-cameras",
        "https://www.excelitas.com/product/pco",
        "https://www.pco-tech.com/",
        "https://www.pco-group.com/",
    ]
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:90]
        save(f"page_{safe}.html", r.text[:400000])
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:90])
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            href = a["href"]
            if re.search(
                r"camera|product|pco\.|panda|edge|dimax|dicam|ultraviolet|scientific",
                t + href,
                re.I,
            ):
                if len(t) < 60:
                    print("  ", t[:50], "->", urljoin(r.url, href)[:100])


if __name__ == "__main__":
    main()
