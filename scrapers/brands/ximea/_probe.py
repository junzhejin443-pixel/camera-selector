"""Probe XIMEA camera finder data sources."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "ximea"
OUT.mkdir(parents=True, exist_ok=True)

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


def main() -> None:
    # products finder page
    r = SESSION.get("https://www.ximea.com/products", timeout=50)
    (OUT / "products.html").write_text(r.text, encoding="utf-8", errors="ignore")
    print("products", r.status_code, len(r.text))

    # common API candidates
    candidates = [
        "https://www.ximea.com/products/json",
        "https://www.ximea.com/api/cameras",
        "https://www.ximea.com/api/products",
        "https://www.ximea.com/products?format=json",
        "https://www.ximea.com/support/wiki/allprod/Industrial-scientific-camera-sensor-fps-frames-speed-calculator",
        "https://www.ximea.com/Downloads/",
    ]
    for url in candidates:
        try:
            rr = SESSION.get(url, timeout=40)
            print("cand", rr.status_code, len(rr.content), url[-70:], rr.headers.get("content-type", "")[:40])
            if rr.status_code == 200 and len(rr.content) > 500:
                slug = re.sub(r"[^a-z0-9]+", "-", url.lower())[-50:]
                (OUT / f"cand_{slug}").write_bytes(rr.content[:500000])
        except Exception as e:
            print("cand fail", url, e)

    html = r.text
    for pat in [
        r"https?://[^\"']+api[^\"']{0,80}",
        r"/api/[^\"']{0,80}",
        r"wp-json[^\"']{0,80}",
        r"graphql[^\"']{0,40}",
        r"camera-finder[^\"']{0,40}",
        r"__NEXT_DATA__",
        r"application/ld\+json",
    ]:
        ms = re.findall(pat, html, re.I)
        if ms:
            print("pat", pat, "->", ms[:6])

    soup = BeautifulSoup(html, "html.parser")
    # product cards
    product_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if re.search(r"/products/.+camera|/products/.+xi[a-z]|/products/.+usb|/products/.+pcie", href, re.I):
            product_links.append(href)
    product_links = sorted(set(product_links))
    print("product_links", len(product_links))
    for L in product_links[:30]:
        print(" ", L[:120])

    # FPS calculator page - often has all camera data
    calc = "https://www.ximea.com/support/wiki/allprod/Industrial-scientific-camera-sensor-fps-frames-speed-calculator"
    rc = SESSION.get(calc, timeout=50)
    (OUT / "fps_calculator.html").write_text(rc.text, encoding="utf-8", errors="ignore")
    print("calc", rc.status_code, len(rc.text))
    models = set(re.findall(r"\b(?:MQ|MC|CB|MX|xi)[A-Z0-9\-]{2,24}\b", rc.text, re.I))
    print("calc models", len(models), sorted(models)[:25])
    # JS data files linked
    for a in BeautifulSoup(rc.text, "html.parser").find_all(["script", "link", "a"], src=True)[:0]:
        pass
    for m in re.findall(r"src=[\"']([^\"']+\.js[^\"']*)[\"']", rc.text):
        if any(k in m.lower() for k in ["camera", "product", "finder", "data", "model"]):
            print("js", m)
    for m in re.findall(r"[\"']([^\"']+\.(?:json|js))[\"']", rc.text):
        if any(k in m.lower() for k in ["camera", "product", "finder", "data", "model", "ximea"]):
            print("asset", m[:120])

    # try sitemap
    for sm in [
        "https://www.ximea.com/sitemap.xml",
        "https://www.ximea.com/sitemap_index.xml",
        "https://www.ximea.com/robots.txt",
    ]:
        try:
            rs = SESSION.get(sm, timeout=30)
            print("sm", sm, rs.status_code, len(rs.content))
            (OUT / Path(sm).name).write_bytes(rs.content[:300000])
            if "product" in rs.text.lower():
                prod = re.findall(r"https://www\.ximea\.com/products/[^\s<]+", rs.text)
                print("  sitemap products", len(set(prod)))
                for p in sorted(set(prod))[:15]:
                    print("   ", p[:110])
        except Exception as e:
            print("sm fail", sm, e)


if __name__ == "__main__":
    main()
