"""Deep probe I-TEK area-scan category and product detail pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "itek_probe"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.i-tek.cn"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)

CATS = [50, 76, 157, 158]


def main() -> None:
    all_product_links: list[str] = []
    for cid in CATS:
        u = f"{BASE}/Product/Camera/AreaScanCameras/{cid}"
        print("\n=== CAT", cid, u)
        r = S.get(u, timeout=40)
        print("status", r.status_code, "len", len(r.text))
        (OUT / f"cat_{cid}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(r.text, "html.parser")

        # find product detail links
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r"/Product/(?:Detail|Camera|Info)|ProductDetail|/p/|Id=", href, re.I):
                full = href if href.startswith("http") else BASE + href
                all_product_links.append(full)
                print(" link", a.get_text(" ", strip=True)[:40], "->", href[:100])

        # any data-id or product cards
        for el in soup.select("[data-id], [data-product], .product-item, .pro-item, .list-item"):
            print(" card", el.name, el.get("class"), str(el)[:200].replace("\n", " "))

        # ajax urls in page
        for pat in [
            r"/[Aa]pi/[^\s\"']+",
            r"GetProduct[^\s\"']*",
            r"productList[^\s\"']*",
            r"loadMore[^\s\"']*",
            r"/Product/[^\s\"']+\d+",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text)))
            if hits:
                print("pat", pat, hits[:15])

        # tables
        tables = soup.find_all("table")
        print("tables", len(tables))
        for i, t in enumerate(tables[:3]):
            rows = t.find_all("tr")
            print(f" table{i} rows={len(rows)}")
            if rows:
                print("  ", [c.get_text(" ", strip=True)[:30] for c in rows[0].find_all(["th", "td"])][:10])
                if len(rows) > 1:
                    print("  ", [c.get_text(" ", strip=True)[:30] for c in rows[1].find_all(["th", "td"])][:10])

        # model-like tokens in HTML
        models = set(re.findall(r"\b(?:UA|UL|UC|UH|UP|UQ|UM|UR|UT|UX|IT|IE|AS)[A-Z0-9\-]{2,}", r.text, re.I))
        print("model tokens", len(models), list(models)[:20])

    # also scan main area page for product detail patterns more broadly
    r = S.get(f"{BASE}/Product/Camera/AreaScanCameras", timeout=40)
    hrefs = re.findall(r'href=["\']([^"\']+)["\']', r.text)
    interesting = [h for h in hrefs if re.search(r"AreaScan|Product|Detail|\d{2,}", h)]
    print("\n=== area page href samples", len(interesting))
    for h in list(dict.fromkeys(interesting))[:40]:
        print(" ", h)

    # try POST common list APIs
    post_candidates = [
        (f"{BASE}/Product/GetProductList", {"id": 50, "page": 1, "pageSize": 100}),
        (f"{BASE}/Product/Camera/GetList", {"type": "AreaScan", "page": 1}),
        (f"{BASE}/api/Product/List", {"categoryId": 50}),
        (f"{BASE}/Product/ProductList", {"cid": 50}),
    ]
    print("\n=== POST tries")
    for u, data in post_candidates:
        try:
            rr = S.post(u, data=data, timeout=20)
            print(rr.status_code, len(rr.content), u, rr.text[:120].replace("\n", " "))
        except Exception as e:
            print("ERR", e, u)

    # ProductCenter
    print("\n=== ProductCenter")
    rr = S.get(f"{BASE}/ProductCenter", timeout=40)
    print(rr.status_code, len(rr.text))
    (OUT / "product_center.html").write_text(rr.text, encoding="utf-8", errors="ignore")
    for a in BeautifulSoup(rr.text, "html.parser").find_all("a", href=True):
        if re.search(r"AreaScan|面阵|UA|Product", a["href"] + a.get_text(), re.I):
            print(" ", a.get_text(" ", strip=True)[:40], a["href"][:100])


if __name__ == "__main__":
    main()
