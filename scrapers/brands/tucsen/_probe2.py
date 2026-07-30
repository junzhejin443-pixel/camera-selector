"""Discover all Tucsen product URLs and inspect detail page specs."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "tucsen"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.tucsen.net"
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

SKIP = re.compile(
    r"tdi|software|learning|faqs|contact|about|job|markets|download|upload|\.pdf|\.rar|page/\d",
    re.I,
)


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:110]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def extract_products(html: str, page_url: str) -> set[str]:
    found: set[str] = set()
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        full = urljoin(page_url, a["href"]).split("?")[0].rstrip("/")
        if "tucsen.net" not in full and "tucsen.com" not in full:
            continue
        if SKIP.search(full):
            continue
        path = full.split("//", 1)[-1]
        # product slug pages: /dhyana-xxx/ /truechrome- /michrome- /fluo- /scmos-dhyana
        if re.search(
            r"tucsen\.net/(dhyana|truechrome|michrome|fluo|scmos-|gemini|apex|litrus)",
            full,
            re.I,
        ):
            if full.count("/") >= 3:
                found.add(full + "/")
    return found


def main() -> None:
    products: set[str] = set()
    hubs = [
        f"{BASE}/products/",
        f"{BASE}/high-sensitivity-products/",
        f"{BASE}/cooled-cmos/",
        f"{BASE}/scmos/",
        f"{BASE}/products-selector/",
    ]
    for page in range(1, 8):
        if page == 1:
            hubs.append(f"{BASE}/products-selector/")
        else:
            hubs.append(f"{BASE}/products-selector/page/{page}/")

    for u in hubs:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[-50:]
        (OUT / f"hub_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        products |= extract_products(r.text, r.url)

    # filter TDI
    cleaned = sorted(p for p in products if not re.search(r"tdi", p, re.I))
    print("PRODUCTS", len(cleaned))
    for p in cleaned:
        print(" ", p)
    (OUT / "product_urls.json").write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")

    # sample details
    for u in cleaned[:4]:
        r = get(u)
        if not r:
            continue
        slug = u.rstrip("/").split("/")[-1]
        (OUT / f"detail_{slug}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print("\n====", slug, "tables", len(soup.find_all("table")))
        print("title", soup.title.get_text(strip=True) if soup.title else None)
        for ti, t in enumerate(soup.find_all("table")[:3]):
            for tr in t.find_all("tr")[:15]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print("  T", ti, cells[:6])
        for dt in soup.find_all("dt")[:15]:
            dd = dt.find_next_sibling("dd")
            print(" dt", dt.get_text(strip=True)[:30], "=>", (dd.get_text(strip=True)[:50] if dd else None))
        # look for 参数 / specs sections
        text = soup.get_text("\n", strip=True)
        for pat in [
            r"分辨率[^\n]{0,40}",
            r"像元[^\n]{0,40}",
            r"帧率[^\n]{0,40}",
            r"接口[^\n]{0,40}",
            r"传感器[^\n]{0,50}",
            r"Resolution[^\n]{0,40}",
            r"Pixel[^\n]{0,40}",
            r"Frame[^\n]{0,40}",
        ]:
            m = re.search(pat, text, re.I)
            if m:
                print(" hit", m.group(0)[:80])


if __name__ == "__main__":
    main()
