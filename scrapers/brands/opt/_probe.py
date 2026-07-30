"""Probe OPT (奥普特) industrial camera pages on optmv.com."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "opt"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.optmv.com"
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


def get(url: str, timeout: int = 50) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="replace")


def main() -> None:
    urls = [
        f"{BASE}/",
        f"{BASE}/product/",
        f"{BASE}/product/index5.html",
        f"{BASE}/content/details87_788.html",  # CC1
        f"{BASE}/content/details87_307.html",  # CH1
        f"{BASE}/content/details87_379481.html",  # CM1
        f"{BASE}/content/details88_255082.html",  # sample product
        f"{BASE}/sitemap.xml",
        f"{BASE}/sitemap_index.xml",
    ]
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u.replace(BASE, ""))[:70]
        save(f"page{safe or '_home'}.html", r.text[:500000])

    # industrial camera index
    r = get(f"{BASE}/product/index5.html")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        links = sorted(
            {
                urljoin(r.url, a["href"])
                for a in soup.find_all("a", href=True)
                if re.search(r"details|相机|camera|index", a["href"] + a.get_text(), re.I)
            }
        )
        print("\nindex links", len(links))
        for x in links[:50]:
            print(" ", x)
        # series titles
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            if "面阵" in t or "相机" in t:
                print("  cam-text", t[:60], "->", urljoin(r.url, a["href"]))

    # series page tables
    for label, u in [
        ("cc1", f"{BASE}/content/details87_788.html"),
        ("ch1", f"{BASE}/content/details87_307.html"),
        ("cm1", f"{BASE}/content/details87_379481.html"),
    ]:
        r = get(u)
        if not r:
            continue
        save(f"series_{label}.html", r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        print(f"\n==== {label} tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:3]):
            rows = []
            for tr in t.find_all("tr")[:12]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            print(f" table {ti} n={len(t.find_all('tr'))}")
            for row in rows[:8]:
                print("  ", row)
        # product links
        prods = [
            urljoin(r.url, a["href"])
            for a in soup.find_all("a", href=True)
            if re.search(r"details88_|OPT-", a["href"] + a.get_text(), re.I)
        ]
        print(" product-ish links", len(set(prods)))
        for x in sorted(set(prods))[:15]:
            print("  ", x)

    # detail product
    r = get(f"{BASE}/content/details88_255082.html")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        print("\nDETAIL tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:4]):
            for tr in t.find_all("tr")[:15]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print(" ", cells)
        text = soup.get_text("\n", strip=True)
        for pat in [r"型号[^\n]{0,40}", r"传感器[^\n]{0,40}", r"分辨率[^\n]{0,40}", r"帧率[^\n]{0,40}"]:
            m = re.search(pat, text)
            if m:
                print("hit", m.group(0)[:80])


if __name__ == "__main__":
    main()
