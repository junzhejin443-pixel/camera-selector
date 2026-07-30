"""Probe imperx.com for camera selector / product data."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "imperx_probe"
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
    "https://www.imperx.com/",
    "https://imperx.com/",
    "https://www.imperx.com/cameras/",
    "https://imperx.com/cameras/",
    "https://www.imperx.com/camera-selector/",
    "https://imperx.com/camera-selector/",
    "https://imperx.com/wp-content/uploads/camera-pages/",
    "https://www.imperx.com/wp-content/uploads/camera-pages/",
    "https://www.imperx.com/wp-json/",
    "https://www.imperx.com/wp-json/wp/v2/types",
    "https://www.imperx.com/wp-json/wp/v2/product",
    "https://www.imperx.com/wp-json/wp/v2/products",
    "https://www.imperx.com/wp-json/wp/v2/posts?per_page=5",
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
        print(r.status_code, len(r.content), "CF" if cf else "ok", r.url[:110])
        name = re.sub(r"[^\w]+", "_", u)[-70:]
        (OUT / f"p_{name}").write_bytes(r.content[:1_000_000])
        if r.status_code != 200 or cf:
            continue
        ct = r.headers.get("content-type") or ""
        if "json" in ct or r.content[:1] in (b"{", b"["):
            try:
                data = r.json()
                if isinstance(data, dict):
                    print("keys", list(data.keys())[:25])
                    if "routes" in data:
                        routes = [
                            k
                            for k in data["routes"]
                            if any(x in k.lower() for x in ("product", "camera", "wc/"))
                        ]
                        print("routes", routes[:30])
                elif isinstance(data, list):
                    print("list", len(data))
                    if data:
                        print("keys0", list(data[0].keys())[:20])
            except Exception as e:
                print("json fail", e, r.text[:120])
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for pat in [
            r"/wp-json/[^\s\"']+",
            r"[^\s\"']+\.json",
            r"/cameras/[^\s\"']+",
            r"camera-selector[^\s\"']*",
            r"cheetah|tiger|bobcat",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:35], hits[:12], "n", len(hits))
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(r"camera|cheetah|tiger|bobcat|selector|product", href + " " + t, re.I):
                links.append((t[:45], href[:120]))
        print("links", len(links))
        for t, h in links[:20]:
            print(" ", t, "->", h)
        models = set(re.findall(r"\b(?:C|T|B)\d{3,5}[A-Z0-9\-]*", r.text))
        print("models sample", list(models)[:15], "n", len(models))


if __name__ == "__main__":
    main()
