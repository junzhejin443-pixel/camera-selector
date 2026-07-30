"""Parse full LT tables + model detail + other Lumenera lines."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "lumenera"
BASE = "https://www.teledynevisionsolutions.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def main() -> None:
    # full table dump
    for label, path in [
        ("usb3", "/products/lt-series-usb3/"),
        ("board", "/products/lt-series-board-level/"),
    ]:
        r = SESSION.get(BASE + path, timeout=50)
        (OUT / f"series_{label}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        t = soup.find("table")
        rows = []
        for tr in t.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        print(f"\n{label} rows={len(rows)}")
        for row in rows:
            print(" ", row)

    # model detail
    u = BASE + "/products/lt-series-usb3/?model=LT-M2450&vertical=machine%20vision&segment=iis"
    r = SESSION.get(u, timeout=50)
    (OUT / "detail_LT-M2450.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    print("\nDETAIL tables", len(soup.find_all("table")))
    text = soup.get_text("\n", strip=True)
    for pat in [
        r"Resolution[^\n]{0,60}",
        r"\d{3,5}\s*[x×]\s*\d{3,5}",
        r"Shutter[^\n]{0,40}",
        r"Optical[^\n]{0,40}",
        r"Format[^\n]{0,40}",
    ]:
        for m in re.finditer(pat, text, re.I):
            print(" hit", m.group(0)[:80])
            break
    # specs blocks
    for table in soup.find_all("table")[:5]:
        for tr in table.find_all("tr")[:20]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                print(" td", cells)

    # about page product links
    r = SESSION.get(
        BASE + "/company/about-teledyne-vision-solutions/teledyne-lumenera/",
        timeout=50,
    )
    soup = BeautifulSoup(r.text, "html.parser")
    for a in soup.find_all("a", href=True):
        t = a.get_text(" ", strip=True)
        href = a["href"]
        if re.search(r"series|camera|lt-|lg-|lw-|industrial", t + href, re.I):
            if "lumenera" in (t + href).lower() or "lt-" in href.lower() or "series" in t.lower():
                print(" about link", t[:50], "->", urljoin(r.url, href))

    # more product pages
    for path in [
        "/products/dragonfly-s-usb3/",
        "/categories/legacy-products/",
        "/products/?q=lumenera",
    ]:
        r = SESSION.get(BASE + path, timeout=40)
        print("extra", path, r.status_code, len(r.content))
        if r.status_code == 200:
            mods = re.findall(r"\b(?:Lt|LT|Lg|Lw)-[A-Z0-9]+\b", r.text)
            print("  models", sorted(set(mods))[:20])


if __name__ == "__main__":
    main()
