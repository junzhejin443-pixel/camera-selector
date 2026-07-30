"""Probe Matrix Vision / Balluff industrial camera pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "matrixvision"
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


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=55, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:130]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    seeds = [
        "https://www.matrix-vision.com/",
        "https://www.matrix-vision.com/en/",
        "https://www.matrix-vision.com/en/products/",
        "https://www.matrix-vision.com/en/products/industrial-cameras/",
        "https://www.matrix-vision.com/products/cameras.html",
        "https://www.balluff.com/en-us/products/areas/A0009",
        "https://www.balluff.com/en-de/products/industrial-cameras",
        "https://www.balluff.com/en/products/industrial-cameras",
        "https://www.matrix-vision.com/en/products/cameras/area-scan-cameras/",
        "https://www.matrix-vision.com/products/industrial-cameras.html",
        "https://webshop.matrix-vision.com/",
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
            if re.search(
                r"camera|mv-|blue|impact|gige|usb|cxp|product|area.?scan|industrial",
                t + full,
                re.I,
            ):
                if len(t) < 60:
                    print("  ", t[:45], "->", full[:110])
                links.add(full.split("#")[0].split("?")[0])

    models = re.findall(r"\bmv[-\s]?[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", " ".join(links), re.I)
    print("models", sorted(set(models))[:40])
    (OUT / "links.json").write_text(json.dumps(sorted(links)[:300], indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
