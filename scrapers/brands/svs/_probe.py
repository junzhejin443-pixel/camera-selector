"""Probe SVS-Vistek industrial area-scan pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "svs"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.svs-vistek.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def get(url: str, timeout: int = 50) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url[:110]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="replace")


def main() -> None:
    urls = [
        f"{BASE}/",
        f"{BASE}/en/industrial-cameras/svs-cameras.php",
        f"{BASE}/en/industrial-cameras/svs-camera-finder.php",
        f"{BASE}/en/industrial-cameras/svs-camera-series-detail.php",
        f"{BASE}/en/products/",
        f"{BASE}/sitemap.xml",
        f"{BASE}/en/sitemap.xml",
    ]
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u.replace(BASE, ""))[:80]
        save(f"page{safe or '_home'}.html", r.text[:500000])

    r = get(f"{BASE}/en/industrial-cameras/svs-cameras.php")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        links = sorted(
            {
                urljoin(r.url, a["href"])
                for a in soup.find_all("a", href=True)
                if re.search(
                    r"camera-series|camera-detail|camera-finder|exo|fxo|hr|shr|evo",
                    a["href"],
                    re.I,
                )
            }
        )
        print("\nseries-ish links", len(links))
        for x in links[:40]:
            print(" ", x)
        tables = soup.find_all("table")
        print("tables", len(tables))
        for ti, t in enumerate(tables[:2]):
            for tr in t.find_all("tr")[:8]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print(" ", cells)

    # sample series + detail
    for u in [
        f"{BASE}/en/industrial-cameras/svs-camera-series-detail.php?g=fxo-25gige",
        f"{BASE}/en/industrial-cameras/svs-camera-series-detail.php?g=svcam-exo-cameralink",
        f"{BASE}/en/industrial-cameras/svs-camera-detail.php?id=hr120MCL",
        f"{BASE}/en/industrial-cameras/svs-camera-detail.php?id=shr461CCX",
    ]:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u.split("?")[-1] if "?" in u else u)[:60]
        save(f"detail_{safe}.html", r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        print(f"\n==== {u}")
        print("title", soup.title.get_text(strip=True) if soup.title else None)
        print("tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:3]):
            rows = []
            for tr in t.find_all("tr")[:12]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            print(f" table {ti} n={len(t.find_all('tr'))}")
            for row in rows[:10]:
                print("  ", row)
        # product links on series
        prods = [
            urljoin(r.url, a["href"])
            for a in soup.find_all("a", href=True)
            if "camera-detail" in a["href"]
        ]
        print(" detail links", len(set(prods)))
        for x in sorted(set(prods))[:12]:
            print("  ", x)

    # camera finder
    r = get(f"{BASE}/en/industrial-cameras/svs-camera-finder.php")
    if r:
        save("camera_finder.html", r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        print("\nfinder tables", len(soup.find_all("table")))
        # json data?
        for sc in soup.find_all("script"):
            t = sc.string or ""
            if re.search(r"cameras|models|exo|resolution", t, re.I) and len(t) > 200:
                print(" script len", len(t), t[:200].replace("\n", " "))
                mods = re.findall(r"\b(?:exo|fxo|hr|shr|evo|hrc)[A-Za-z0-9\-]+\b", t, re.I)
                print("  models", len(set(mods)), list(sorted(set(mods)))[:15])


if __name__ == "__main__":
    main()
