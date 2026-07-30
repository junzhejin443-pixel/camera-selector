"""Probe 博视像元 BOPIXEL site structure."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "bopixel"
OUT.mkdir(parents=True, exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

SEEDS = [
    "https://www.bopixel.com/",
    "https://bopixel.com/",
    "https://bopixel.com/index.html",
    "https://bopixel.com/product-index.html",
    "https://en.bopixel.com/index.html",
    "https://en.bopixel.com/product-index.html",
    "https://bopixel.com/product-3d.html",
]


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    all_links: set[str] = set()
    for u in SEEDS:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:80]
        (OUT / f"page_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            t = a.get_text(" ", strip=True)
            if re.search(
                r"product|camera|面阵|线阵|相机|cxp|gige|usb|系列|series|scan|3d",
                t + full,
                re.I,
            ):
                print("  ", t[:40], "->", full[:110])
                all_links.add(full.split("#")[0])

    # try common product list patterns
    more = [
        "https://bopixel.com/product.html",
        "https://bopixel.com/products.html",
        "https://bopixel.com/product-list.html",
        "https://bopixel.com/camera.html",
        "https://bopixel.com/product-area.html",
        "https://bopixel.com/product-area-scan.html",
        "https://bopixel.com/product-high-speed.html",
        "https://bopixel.com/product-cxp.html",
        "https://www.bopixel.com/product-index.html",
        "https://en.bopixel.com/product.html",
    ]
    for u in more:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:80]
        (OUT / f"page_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            t = a.get_text(" ", strip=True)
            if re.search(r"product|camera|\.html|面阵|高速|系列", t + full, re.I):
                if len(t) < 50:
                    print("  ", t[:40], "->", full[:110])
                    all_links.add(full.split("#")[0])

    (OUT / "links.json").write_text(
        json.dumps(sorted(all_links), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("TOTAL links", len(all_links))


if __name__ == "__main__":
    main()
