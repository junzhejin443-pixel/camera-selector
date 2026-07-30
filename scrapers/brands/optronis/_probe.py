"""Probe optronis.com for machine vision / area-scan products."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "optronis_probe"
OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
    }
)

URLS = [
    "https://optronis.com/",
    "https://optronis.com/en/",
    "https://optronis.com/eu",
    "https://optronis.com/en/products/",
    "https://optronis.com/products/",
    "https://optronis.com/machine-vision/",
    "https://optronis.com/en/machine-vision/",
    "https://optronis.com/produkt-uebersicht/",
    "https://optronis.com/en/product-overview/",
    "https://optronis.com/wp-json/wp/v2/products",
    "https://optronis.com/wp-json/wp/v2/product",
    "https://optronis.com/wp-json/",
]


def main() -> None:
    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=40, allow_redirects=True)
        except Exception as e:
            print("ERR", type(e).__name__, e)
            continue
        cf = "Just a moment" in r.text
        print(r.status_code, len(r.content), "CF" if cf else "ok", r.url[:100])
        name = re.sub(r"[^\w]+", "_", u)[-70:]
        (OUT / f"p_{name}").write_bytes(r.content[:800000])
        if r.status_code != 200 or cf:
            continue
        ct = r.headers.get("content-type") or ""
        if "json" in ct or r.content[:1] in (b"{", b"["):
            try:
                data = r.json()
                print("json", type(data).__name__, str(data)[:300] if not isinstance(data, list) else f"list[{len(data)}]")
                if isinstance(data, dict) and "routes" in data:
                    routes = [k for k in data["routes"] if "product" in k.lower()]
                    print("product routes", routes[:25])
            except Exception as e:
                print("json fail", e)
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for pat in [
            r"/wp-json/[^\s\"']+",
            r"/products/[^\s\"']+",
            r"cyclone[^\s\"']*",
            r"camperform[^\s\"']*",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:30], hits[:12])
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(
                r"cyclone|camperform|product|machine.?vision|cp70|cp90|camera",
                href + " " + t,
                re.I,
            ):
                links.append((t[:50], href[:130]))
        print("links", len(links))
        for t, h in links[:25]:
            print(" ", t, "->", h)
        models = set(
            re.findall(
                r"\b(?:Cyclone(?:Plus|Fiber)?|CP\d+|CamPerform)[A-Za-z0-9\-_/]*",
                r.text,
                re.I,
            )
        )
        print("models", len(models), list(models)[:15])


if __name__ == "__main__":
    main()
