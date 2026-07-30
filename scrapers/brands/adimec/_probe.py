"""Probe adimec.com for industrial / machine vision cameras."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "adimec_probe"
OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

URLS = [
    "https://www.adimec.com/",
    "https://www.adimec.com/cameras/",
    "https://www.adimec.com/cameras/machine-vision-cameras/",
    "https://www.adimec.com/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/",
    "https://www.adimec.com/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/sapphire-series/",
    "https://www.adimec.com/cameras/machine-vision-cameras/qs-series/",
    "https://www.adimec.com/wp-json/",
    "https://www.adimec.com/wp-json/wp/v2/types",
    "https://www.adimec.com/wp-json/wp/v2/product",
    "https://www.adimec.com/wp-json/wp/v2/products",
    "https://www.adimec.com/wp-json/wp/v2/posts?per_page=5",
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
        (OUT / f"p_{name}").write_bytes(r.content[:900000])
        if r.status_code != 200 or cf:
            continue
        ct = r.headers.get("content-type") or ""
        if "json" in ct or r.content[:1] in (b"{", b"["):
            try:
                data = r.json()
                if isinstance(data, dict):
                    print("keys", list(data.keys())[:20])
                    if "routes" in data:
                        routes = [k for k in data["routes"] if "product" in k.lower() or "camera" in k.lower()]
                        print("routes", routes[:30])
                elif isinstance(data, list):
                    print("list", len(data), list(data[0].keys())[:15] if data else None)
            except Exception as e:
                print("json fail", e)
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for pat in [
            r"/wp-json/[^\s\"']+",
            r"/cameras/[^\s\"']+",
            r"quartz|sapphire|diamond|opal|q-\d|s-\d",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:40], hits[:12], "n", len(hits))
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(r"camera|series|quartz|sapphire|diamond|finder|q-|s-", href + t, re.I):
                links.append((t[:45], href[:120]))
        print("links", len(links))
        for t, h in links[:25]:
            print(" ", t, "->", h)


if __name__ == "__main__":
    main()
