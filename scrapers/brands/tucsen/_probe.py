"""Probe 鑫图光电 Tucsen product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "tucsen"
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


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:120]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    seeds = [
        "https://www.tucsen.net/",
        "https://www.tucsen.com/",
        "https://www.tucsen.net/products/",
        "https://www.tucsen.com/products/",
        "https://www.tucsen.net/product/",
        "https://en.tucsen.com/",
        "https://www.tucsen.com/en/",
        "https://www.tucsen.net/scmos/",
        "https://www.tucsen.net/dhyana/",
        "https://www.tucsen.net/cameras/",
    ]
    links: set[str] = set()
    for u in seeds:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:70]
        (OUT / f"page_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"]).split("#")[0]
            t = a.get_text(" ", strip=True)
            if re.search(
                r"product|dhyana|fluo|camera|scmos|cmos|系列|选型|gemini|michrome|truechrome",
                t + full,
                re.I,
            ):
                if len(t) < 60:
                    print("  ", t[:45], "->", full[:110])
                links.add(full)

    # sitemap
    for sm in [
        "https://www.tucsen.net/sitemap.xml",
        "https://www.tucsen.com/sitemap.xml",
        "https://www.tucsen.net/sitemap_index.xml",
    ]:
        r = get(sm)
        if not r:
            continue
        locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
        print("sitemap", sm, len(locs))
        for x in locs:
            if re.search(r"dhyana|fluo|camera|product|scmos|gemini|mirome|chrome", x, re.I):
                links.add(x.rstrip("/"))
                print("  ", x)

    cleaned = sorted(links)
    print("LINKS", len(cleaned))
    (OUT / "links.json").write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
