"""Deep probe Adimec portfolio, series pages, product detail specs."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "adimec_probe"
BASE = "https://www.adimec.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
)

PAGES = [
    "/cameras/camera-portfolio/",
    "/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/",
    "/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/sapphire-series/",
    "/cameras/machine-vision-cameras/quartz-series/",
    "/cameras/machine-vision-cameras/qs-series/",
    "/cameras/machine-vision-cameras/diamond-series-for-display-inspection/",
    "/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/diamond-uv-series/",
    "/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/diamond-swir-series/",
    "/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/sapphire-series/the-sapphire-s-65a70-camera/",
    "/cameras/machine-vision-cameras-for-inline-inspections-and-metrology/sapphire-series/the-sapphire-s-65a35-camera/",
]


def main() -> None:
    # portfolio CPT
    for t in ["dt_portfolio", "dt_gallery"]:
        r = S.get(f"{BASE}/wp-json/wp/v2/{t}", params={"per_page": 20}, timeout=40)
        print(t, r.status_code, r.headers.get("X-WP-Total"), len(r.content))
        if r.status_code == 200:
            data = r.json()
            if data:
                print(" keys", list(data[0].keys())[:15])
                print(" sample", data[0].get("slug"), data[0].get("link"))
            (OUT / f"api_{t}.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2)[:100000], encoding="utf-8"
            )

    all_links: set[str] = set()
    for path in PAGES:
        u = BASE + path
        print("\n===", u)
        try:
            r = S.get(u, timeout=45)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.text))
        name = re.sub(r"[^\w]+", "_", path.strip("/"))[-60:]
        (OUT / f"page_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:80])
        tables = soup.find_all("table")
        print("tables", len(tables))
        for i, t in enumerate(tables[:3]):
            rows = t.find_all("tr")
            print(f" t{i} rows={len(rows)}")
            for tr in rows[:6]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                print("  ", cells[:8])
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(
                r"s-\d|q-\d|d-\d|sapphire|quartz|diamond|n-\d",
                href + " " + t,
                re.I,
            ):
                full = href if href.startswith("http") else BASE + href
                all_links.add(full.split("#")[0])
                if re.search(r"S-\d|Q-\d|D-\d", t, re.I) or re.search(
                    r"the-sapphire|the-quartz|d-\d", href, re.I
                ):
                    print("  model-link", t[:40], "->", href[:110])
        # specs blocks
        text = soup.get_text("\n", strip=True)
        for key in ("Resolution", "Sensor", "Frame rate", "Interface", "Shutter", "Pixel"):
            if key in text:
                idx = text.find(key)
                print(" hit", key, text[idx : idx + 90].replace("\n", " | "))

    print("\n=== links", len(all_links))
    for h in sorted(all_links)[:50]:
        print(h)


if __name__ == "__main__":
    main()
