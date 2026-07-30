"""Extract embedded product JSON cards from Hamamatsu category pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "hamamatsu"
BASE = "https://www.hamamatsu.com"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 Chrome/122", "Accept-Language": "en-US,en;q=0.9"})

CATS = [
    ("TDI", "/eu/en/product/cameras/tdi-cameras.html"),
    ("board-TDI", "/eu/en/product/cameras/board-level-tdi-cameras.html"),
    ("xray-line", "/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras.html"),
    ("xray-dual", "/eu/en/product/cameras/x-ray-line-scan-cameras/dual-energy-x-ray-line-scan-cameras.html"),
    ("xray-tdi", "/eu/en/product/cameras/x-ray-tdi-cameras.html"),
]


def extract_cards(html: str) -> list[dict]:
    cards = []
    # objects with typeName and detailUrl
    for m in re.finditer(
        r'\{"order":\d+,"newState":(?:true|false),"typeName":".*?"detailUrl":".*?"\}',
        html,
    ):
        try:
            obj = json.loads(m.group(0))
            cards.append(obj)
        except json.JSONDecodeError:
            pass
    # broader: typeName blocks
    if not cards:
        for m in re.finditer(r'\{"order":\d+.*?documentSize":"[^"]*"\}\]\}', html):
            try:
                obj = json.loads(m.group(0))
                cards.append(obj)
            except json.JSONDecodeError:
                # try fix trailing
                pass
    return cards


def main() -> None:
    all_cards = []
    for cat, path in CATS:
        url = BASE + path
        r = S.get(url, timeout=50)
        print(cat, r.status_code, len(r.content))
        # dump JSON-looking product arrays
        # Find method arrays after typeName
        for m in re.finditer(
            r'\{"order":(?P<body>.*?"documentSize":"[^"]*"\})\}',
            r.text,
            re.S,
        ):
            raw = "{" + '"order":' + m.group("body") + "}"
            # might be incomplete
            pass

        # simpler: find all typeName values and nearby method JSON
        for m in re.finditer(
            r'"typeName":"(C[^"]+)".*?"detailUrl":"([^"]+)".*?"method":(\[.*?\])',
            r.text,
        ):
            model = m.group(1)
            detail = m.group(2)
            try:
                method = json.loads(m.group(3))
            except json.JSONDecodeError:
                method = []
            specs = {x.get("label"): x.get("value") for x in method if isinstance(x, dict)}
            card = {
                "category": cat,
                "model": model,
                "detailUrl": detail,
                "specs": specs,
            }
            all_cards.append(card)
            print(" ", model, detail[:80])
            print("   specs", specs)

    # also try product detail for full specs
    for card in all_cards[:3]:
        url = card["detailUrl"]
        if url.startswith("/"):
            url = BASE + url if not url.startswith("http") else url
        # fix missing scheme
        if url.startswith("http") is False and "hamamatsu" in url:
            url = "https://" + url.lstrip("/")
        if not url.startswith("http"):
            url = "https://www.hamamatsu.com" + url if url.startswith("/") else url
        print("\nfetch", url)
        try:
            rr = S.get(url, timeout=50)
        except Exception as e:
            print(" fail", e)
            continue
        print(" ", rr.status_code, len(rr.content), rr.url[:100])
        soup = BeautifulSoup(rr.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:90])
        for tr in soup.find_all("tr")[:30]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if len(cells) >= 2:
                print("  ", cells[0][:40], "=", cells[1][:80])

    (OUT / "cards.json").write_text(
        json.dumps(all_cards, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("total cards", len(all_cards))


if __name__ == "__main__":
    main()
