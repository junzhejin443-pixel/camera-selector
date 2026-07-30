"""Probe BOPIXEL high-speed area-scan series + product detail pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "bopixel"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.bopixel.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    hub = f"{BASE}/product-high-speed.html"
    r = get(hub)
    if not r:
        return
    (OUT / "product-high-speed.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    series: list[str] = []
    for a in soup.find_all("a", href=True):
        full = urljoin(r.url, a["href"])
        if "product-speed-succession" in full or "product-pub" in full:
            series.append(full.split("#")[0])
    series = sorted(set(series))
    print("SERIES", len(series))
    for s in series:
        print(" ", s)

    product_urls: set[str] = set()
    for su in series:
        rr = get(su)
        if not rr:
            continue
        slug = su.rstrip("/").split("/")[-1]
        (OUT / f"series_{slug}").write_text(rr.text, encoding="utf-8", errors="replace")
        # rename with .html
        (OUT / f"series_{slug}.html").write_text(rr.text, encoding="utf-8", errors="replace")
        ss = BeautifulSoup(rr.text, "html.parser")
        print("\n==== series", su)
        print(" title", ss.title.get_text(strip=True) if ss.title else None)
        print(" tables", len(ss.find_all("table")))
        # tables content sample
        for ti, t in enumerate(ss.find_all("table")[:2]):
            for tr in t.find_all("tr")[:8]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print("  T", ti, cells[:8])
        for a in ss.find_all("a", href=True):
            full = urljoin(rr.url, a["href"])
            t = a.get_text(" ", strip=True)
            if re.search(r"product-speed|/product-|\.html", full) and re.search(
                r"详情|detail|型号|规格|product|相机|\d", t + full, re.I
            ):
                if "succession" not in full or re.search(r"/\d+\.html", full):
                    pass
            # product detail patterns
            if re.search(r"product-speed-detail|product-detail|product-info|/product/\d", full, re.I):
                product_urls.add(full.split("#")[0])
                print("  prod?", t[:30], full)
            if re.search(r"product-speed-succession/\d+", full) and full not in series:
                # maybe sub products
                pass
            # often: product-xxx/id.html
            if re.search(r"product-[a-z-]+/\d+\.html", full) and "succession" not in full:
                product_urls.add(full.split("#")[0])
                print("  item", t[:40], full)

        # also look for model codes in page
        text = ss.get_text("\n", strip=True)
        models = re.findall(r"\b[A-Z]{1,4}[-_]?\d{2,}[A-Z0-9\-_]{0,20}\b", text)
        print("  model-like", sorted(set(models))[:30])

    # also try EN hub
    er = get("https://en.bopixel.com/product-high-speed.html")
    if er:
        (OUT / "en_product-high-speed.html").write_text(er.text, encoding="utf-8", errors="replace")
        es = BeautifulSoup(er.text, "html.parser")
        for a in es.find_all("a", href=True):
            full = urljoin(er.url, a["href"])
            if "succession" in full or re.search(r"/\d+\.html", full):
                print("EN", a.get_text(" ", strip=True)[:40], full)

    print("\nPRODUCT URLS", len(product_urls))
    for u in sorted(product_urls):
        print(" ", u)
    (OUT / "product_urls_probe.json").write_text(
        json.dumps(sorted(product_urls), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # sample one series deeply - parse all links
    if series:
        rr = get(series[0])
        if rr:
            ss = BeautifulSoup(rr.text, "html.parser")
            print("\nALL HREFS series0")
            for a in ss.find_all("a", href=True):
                print(" ", a.get_text(" ", strip=True)[:35], "->", urljoin(rr.url, a["href"])[:100])


if __name__ == "__main__":
    main()
