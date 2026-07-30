"""Deep probe sentech.co.jp product categories and detail pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "omron_probe"
BASE = "https://sentech.co.jp"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

# area-scan oriented categories (exclude pure line-scan if possible)
CATS = [
    "/en/products_cate/gige-camera",
    "/en/products_cate/usb3vision-camera",
    "/en/products_cate/coaxpress-camera",
    "/en/products_cate/cameralink-camera",
    "/en/products_cate/usb-camera",
    "/en/products_cate/swir-camera",
    "/en/products_cate/mipi-camera",
    "/en/products_cate/hd-camera",
    "/en/products_cate/optclink-camera",
    "/en/products_cate/3cmos-camera",
    "/en/products_cate/liquidlens-camera",
    "/en/products_cate/lenscontrol-camera",
    "/en/products_cate/gvif-camera",
    "/en/products_cate/uvc-camera",
    # line scan separately - skip for area phase unless mixed
    "/en/products_cate/line-camera",
]


def main() -> None:
    all_links: set[str] = set()
    for path in CATS:
        u = BASE + path
        print("\n===", u)
        try:
            r = S.get(u, timeout=45)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.text))
        name = path.strip("/").replace("/", "_")
        (OUT / f"cat_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:80])
        # product cards
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r"/en/products/|/products/|stc-", href, re.I):
                full = href if href.startswith("http") else BASE + href
                all_links.add(full)
        models = set(re.findall(r"STC-[A-Z0-9\-]+", r.text, re.I))
        print("STC models", len(models), list(models)[:10])
        # tables
        tables = soup.find_all("table")
        print("tables", len(tables))
        for i, t in enumerate(tables[:2]):
            rows = t.find_all("tr")
            print(f" t{i} rows={len(rows)}")
            if rows:
                print("  ", [c.get_text(" ", strip=True)[:30] for c in rows[0].find_all(["th", "td"])][:10])
            if len(rows) > 1:
                print("  ", [c.get_text(" ", strip=True)[:30] for c in rows[1].find_all(["th", "td"])][:10])
        # api
        for pat in [r"/wp-json/[^\s\"']+", r"/api/[^\s\"']+", r"admin-ajax\.php", r"\?p=\d+"]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat, hits[:10])

    print("\n=== unique product-ish links", len(all_links))
    for h in sorted(all_links)[:40]:
        print(h)

    # sample product page
    samples = [h for h in all_links if re.search(r"stc-|/products/", h, re.I)][:5]
    if not samples:
        # try construct from known model
        samples = [f"{BASE}/en/products/stc-mbs43poe/"]
    for u in samples:
        print("\nDETAIL", u)
        try:
            r = S.get(u, timeout=40)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.text), r.url)
        (OUT / ("detail_" + re.sub(r"[^\w]+", "_", u)[-50:] + ".html")).write_text(
            r.text, encoding="utf-8", errors="ignore"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for table in soup.find_all("table")[:3]:
            rows = table.find_all("tr")
            print(" table", len(rows))
            for tr in rows[:12]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if cells:
                    print("  ", cells[:4])
        # definition lists
        for dl in soup.find_all("dl")[:3]:
            print(" dl", dl.get_text(" | ", strip=True)[:200])


if __name__ == "__main__":
    main()
