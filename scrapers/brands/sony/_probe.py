"""Probe Sony industrial / machine vision camera pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "sony"
OUT.mkdir(parents=True, exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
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
        "https://pro.sony/ue_US/products/machine-vision",
        "https://pro.sony/en_GB/products/machine-vision",
        "https://www.image-sensing-solutions.eu/",
        "https://www.image-sensing-solutions.eu/products.html",
        "https://www.sony-semicon.com/en/products/is/industry/index.html",
        "https://www.sony.co.jp/Products/ISP/en/",
        "https://www.sony.net/Products/ISP/",
        "https://www.sony.net/Products/ISP/en/products/",
        "https://pro.sony/ue_US/products/digital-camera-solutions",
        "https://www.sony-asia.com/pro/products/machine-vision-cameras",
    ]
    links: set[str] = set()
    for u in seeds:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:70]
        (OUT / f"page_{safe}.html").write_text(r.text[:500000], encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:90])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            t = a.get_text(" ", strip=True)
            if re.search(r"xcg|xcl|xcu|machine.?vision|camera|gige|usb3|product", t + full, re.I):
                if len(t) < 70:
                    print("  ", t[:45], "->", full[:110])
                links.add(full.split("#")[0])

    # product model patterns
    models = re.findall(r"\bXC[GLU][-A-Z0-9]+\b", " ".join(links) + " " + "".join(
        (OUT / f).read_text(encoding="utf-8", errors="replace")[:100000]
        for f in list(OUT.glob("page_*.html"))[:5]
        if (OUT / f).exists()
    ), re.I)
    print("models sample", sorted(set(models))[:40])
    (OUT / "links.json").write_text(json.dumps(sorted(links)[:200], indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
