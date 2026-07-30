"""Probe 汇川视觉 product list + detail + sitemap."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "inovance"
BASE = "http://www.inovance-iv.cn"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)
SESSION.verify = False  # host cert issues on https


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    import urllib3

    urllib3.disable_warnings()

    # sitemap
    r = get(f"{BASE}/sitemap.xml")
    if r:
        (OUT / "sitemap.xml").write_text(r.text, encoding="utf-8", errors="replace")
        locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
        print("locs", len(locs))
        for x in locs:
            if re.search(r"product|相机|camera|面阵|list", x, re.I):
                print(" ", x)

    # list pages
    for path in [
        "/products_list/2.html",  # 面阵
        "/products_list/3.html",  # 大面阵
        "/products_list/1.html",
        "/products_list/6.html",
        "/products_list/16.html",  # 线阵 - peek only
        "/products_list_2/13343036.html",
    ]:
        r = get(BASE + path)
        if not r:
            continue
        safe = path.strip("/").replace("/", "_")
        (OUT / f"list_{safe}").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", path, "title", (soup.title.get_text(strip=True) if soup.title else "")[:60])
        # product cards
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            full = urljoin(r.url, href)
            if re.search(r"product|goods|detail|item|相机", href + t, re.I):
                links.append((t[:50], full))
        # unique
        seen = set()
        for t, u in links:
            if u in seen:
                continue
            seen.add(u)
            if re.search(r"products_detail|product_detail|/product/|goods", u, re.I) or (
                t and len(t) > 2 and "相机" not in t[:2]
            ):
                print("  ", t, "->", u)
        print(" total interesting links", len(seen))
        # tables
        print(" tables", len(soup.find_all("table")))
        # models in text
        text = soup.get_text(" ", strip=True)
        mods = re.findall(r"\b[A-Z]{1,4}\d{2,}[A-Z0-9\-]{2,20}\b", text)
        print(" model-like", len(set(mods)), list(sorted(set(mods)))[:20])
        # list items class
        for sel in [".product", ".goods", ".list", "li", ".item"]:
            els = soup.select(sel)
            if 3 < len(els) < 200:
                print(" ", sel, len(els), els[0].get_text(" ", strip=True)[:80])

    # if we found detail URLs, fetch one
    r = get(BASE + "/products_list/2.html")
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        details = []
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            if re.search(r"products_detail|product_detail|/detail", full, re.I):
                details.append(full)
        details = sorted(set(details))
        print("\ndetail urls", len(details))
        for u in details[:5]:
            print(" ", u)
            rd = get(u)
            if not rd:
                continue
            (OUT / ("detail_" + re.sub(r"[^\w\-]+", "_", u)[-40:] + ".html")).write_text(
                rd.text, encoding="utf-8", errors="replace"
            )
            sd = BeautifulSoup(rd.text, "html.parser")
            print("  title", (sd.title.get_text(strip=True) if sd.title else "")[:80])
            print("  tables", len(sd.find_all("table")))
            for ti, t in enumerate(sd.find_all("table")[:3]):
                for tr in t.find_all("tr")[:12]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if any(cells):
                        print("   ", cells)
            # specs dl
            text = sd.get_text("\n", strip=True)
            for pat in [r"型号[^\n]{0,40}", r"分辨率[^\n]{0,40}", r"传感器[^\n]{0,40}", r"帧率[^\n]{0,40}", r"接口[^\n]{0,40}"]:
                m = re.search(pat, text)
                if m:
                    print("  hit", m.group(0)[:70])


if __name__ == "__main__":
    main()
