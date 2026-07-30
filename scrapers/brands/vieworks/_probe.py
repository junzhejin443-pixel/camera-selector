"""Probe Vieworks vision site for area-scan camera data/API."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "vieworks_probe"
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
    "https://vision.vieworks.com/en/camera/area_scan",
    "https://vision.vieworks.com/en/camera/finder",
    "https://vision.vieworks.com/cn/camera/area_scan",
    "https://vision.vieworks.com/cn/camera/finder",
    "https://www.vieworks.com/",
    "https://vision.vieworks.com/",
]


def main() -> None:
    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=40, allow_redirects=True)
        except Exception as e:
            print("ERR", e)
            continue
        cf = "Just a moment" in r.text
        print(r.status_code, len(r.content), "CF" if cf else "ok", r.url[:100])
        name = re.sub(r"[^\w]+", "_", u)[-60:]
        (OUT / f"page_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code != 200 or cf:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:80])
        for sc in soup.find_all("script", src=True):
            src = sc["src"]
            if any(k in src.lower() for k in ("app", "main", "chunk", "camera", "finder", "product")):
                print(" script", src[:140])
        for pat in [
            r"/api/[^\s\"']+",
            r"[^\s\"']+\.json",
            r"graphql[^\s\"']*",
            r"/camera/[^\s\"']+",
            r"finder[^\s\"']*",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:25], hits[:15])
        # product links
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r"camera|VC-|VQ-|VH-|VP-|area", href + a.get_text(), re.I):
                links.append((a.get_text(" ", strip=True)[:40], href[:120]))
        print("links", len(links))
        for t, h in links[:20]:
            print(" ", t, "->", h)

    # API guesses
    guesses = [
        "https://vision.vieworks.com/api/cameras",
        "https://vision.vieworks.com/en/api/camera/list",
        "https://vision.vieworks.com/api/camera/finder",
        "https://vision.vieworks.com/en/camera/finder/data",
        "https://vision.vieworks.com/en/camera/area_scan/list",
        "https://vision.vieworks.com/assets/data/cameras.json",
        "https://vision.vieworks.com/data/camera.json",
        "https://vision.vieworks.com/en/camera/area_scan.json",
    ]
    print("\n=== guesses")
    for u in guesses:
        try:
            r = S.get(u, timeout=20)
            print(r.status_code, len(r.content), (r.headers.get("content-type") or "")[:40], u[:90])
            if r.status_code == 200 and len(r.content) > 100:
                (OUT / ("g_" + re.sub(r"[^\w]+", "_", u)[-50:])).write_bytes(r.content[:500000])
        except Exception as e:
            print("ERR", e, u)


if __name__ == "__main__":
    main()
