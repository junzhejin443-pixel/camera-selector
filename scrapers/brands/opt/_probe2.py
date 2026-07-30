"""Deeper OPT probe: page HTML structure, APIs, downloads, more series."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "opt"
BASE = "https://www.optmv.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": BASE + "/",
    }
)


def main() -> None:
    # list raw files
    print("raw files", [p.name for p in OUT.iterdir()][:30])

    for name in sorted(OUT.glob("page_content_details*.html"))[:5]:
        html = name.read_text(encoding="utf-8", errors="replace")
        print("\n====", name.name, "len", len(html))
        print(html[:1200].replace("\n", " ")[:800])
        # find interesting urls
        urls = re.findall(r"""(?:src|href|url|ajax|action)\s*[=:]\s*['\"]([^'\"]+)""", html, re.I)
        for u in urls:
            if re.search(r"api|list|json|ajax|product|camera|excel|xls|pdf|download", u, re.I):
                print("  url", u)
        # content divs
        soup = BeautifulSoup(html, "html.parser")
        for sel in [".content", "#content", ".product", ".detail", ".table", "iframe"]:
            els = soup.select(sel)
            if els:
                print(" ", sel, len(els), els[0].get_text(" ", strip=True)[:150])

    # try product category pages
    for path in [
        "/product/index5.html",
        "/product/index6.html",
        "/product/index7.html",
        "/product/index8.html",
        "/product/index9.html",
        "/product/index12.html",
        "/product/index13.html",
        "/product/index14.html",
        "/product/index16.html",
        "/product/index18.html",
        "/service/download.html",
    ]:
        r = SESSION.get(BASE + path, timeout=40)
        print(f"\nGET {r.status_code} {len(r.content)} {path}")
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        print(" title", title[:80])
        # links with 面阵 or series
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            if any(k in t for k in ("面阵", "线扫", "相机", "CC1", "CM1", "CH1", "CL", "CU")):
                print("  ", t[:50], "->", urljoin(BASE, a["href"]))

    # try common CMS list APIs
    for api in [
        "/ajax/productlist.ashx",
        "/ajax/GetProductList.ashx",
        "/api/product/list",
        "/content/productlist.aspx",
        "/e/extend/searchpage/index.php",
        "/e/action/ListInfo/?classid=88",
        "/e/action/ListInfo/?classid=87",
        "/e/action/ShowInfo.php?classid=88&id=255082",
    ]:
        try:
            r = SESSION.get(BASE + api, timeout=20)
            print("API", api, r.status_code, len(r.content), r.text[:100].replace("\n", " "))
        except Exception as e:
            print("API fail", api, e)

    # fetch all details88 from sitemap
    sm = (OUT / "page_sitemap_xml.html").read_text(encoding="utf-8", errors="replace")
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    d88 = [x for x in locs if "details88_" in x]
    print("\ndetails88 count", len(d88))
    # also search sitemap for 面阵 / OPT-CC / OPT-CM
    for x in locs:
        if re.search(r"OPT-|面阵|CC1|CM1|CH1|details8", x, re.I):
            print(" sm", x)

    # parse one product detail more carefully
    r = SESSION.get("https://www.optmv.com/content/details88_255082.html", timeout=40)
    (OUT / "detail_cc1_sample.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    print("\nDETAIL title", soup.title.get_text(strip=True) if soup.title else None)
    print("h1", [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])[:10]])
    text = soup.get_text("\n", strip=True)
    print("text sample:\n", text[:2000])
    # OPT models in text
    models = re.findall(r"OPT-[A-Z0-9\-]+", text, re.I)
    print("models", models[:20])

    # search google-style: list page with more products via search
    for q in ["面阵相机", "OPT-CC1", "工业面阵"]:
        r = SESSION.get(BASE + "/search.aspx", params={"key": q}, timeout=30)
        print("search", q, r.status_code, len(r.content), r.url)
        if r.status_code == 200 and len(r.content) > 1000:
            (OUT / f"search_{q}.html").write_text(r.text[:200000], encoding="utf-8", errors="replace")
            mods = re.findall(r"OPT-[A-Z0-9\-]+", r.text, re.I)
            print("  models", len(set(mods)), list(set(mods))[:15])
            hrefs = re.findall(r'href=["\']([^"\']*details88_[^"\']+)', r.text)
            print("  details88 hrefs", len(set(hrefs)), list(set(hrefs))[:10])


if __name__ == "__main__":
    main()
