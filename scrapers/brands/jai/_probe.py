"""Probe JAI official site for area-scan cameras."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "jai_probe"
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
    "https://www.jai.com/",
    "https://www.jai.com/products",
    "https://www.jai.com/products/area-scan",
    "https://www.jai.com/en/products",
    "https://www.jai.com/en/products/area-scan-cameras",
    "https://www.jai.com/products/cameras",
    "https://www.jai.com/cameras",
    "https://www.jai.com/machine-vision-cameras",
    "https://www.jai.com/products/spark",
    "https://www.jai.com/products/go",
    "https://www.jai.com/products/apex",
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
        name = re.sub(r"[^\w]+", "_", u)[-60:]
        (OUT / f"p_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code != 200 or cf:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for sc in soup.find_all("script", src=True):
            src = sc["src"]
            if any(k in src.lower() for k in ("app", "main", "chunk", "product", "camera")):
                print(" script", src[:140])
        for pat in [
            r"/api/[^\s\"']+",
            r"[^\s\"']+\.json",
            r"wp-json[^\s\"']*",
            r"/products/[^\s\"']+",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:25], hits[:12])
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(
                r"area|spark|go-|apex|camera|product|finder|fusion|sweep",
                href + " " + t,
                re.I,
            ):
                links.append((t[:45], href[:120]))
        print("links", len(links))
        for t, h in links[:20]:
            print(" ", t, "->", h)
        models = set(re.findall(r"\b(?:SP|GO|AP|SW|FS|AM|CM|BM)-[A-Z0-9\-]+", r.text, re.I))
        print("models", len(models), list(models)[:12])


if __name__ == "__main__":
    main()
