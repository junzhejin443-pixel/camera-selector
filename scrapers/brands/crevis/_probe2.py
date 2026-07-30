"""List Crevis vision camera products and parse one detail page."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "crevis"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.crevis.co.kr"

LISTS = [
    ("std", f"{BASE}/Product/productListD2?depth1=2"),
    ("std10", f"{BASE}/Product/productListD3?depth1=2&depth2=10"),
    ("polar", f"{BASE}/Product/productListD3?depth1=2&depth2=11"),
    ("swir", f"{BASE}/Product/productListD3?depth1=2&depth2=19"),
    ("3cmos", f"{BASE}/Product/productListD3?depth1=2&depth2=20"),
    ("custom", f"{BASE}/Product/productListD3?depth1=2&depth2=21"),
    ("cxp", f"{BASE}/Product/productListD3?depth2=10&depth3=34"),
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            locale="ko-KR",
        )
        page.set_default_timeout(60000)
        all_products = {}
        for tag, url in LISTS:
            print("\n====", tag, url)
            try:
                page.goto(url, wait_until="commit", timeout=60000)
                page.wait_for_timeout(3500)
                # scroll
                try:
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(1000)
                except Exception:
                    pass
                html = page.content()
                (RAW / f"list_{tag}.html").write_text(html, encoding="utf-8", errors="replace")
                soup = BeautifulSoup(html, "html.parser")
                print("title", page.title(), "len", len(html))
                n = 0
                for a in soup.find_all("a", href=True):
                    h = a["href"]
                    if not re.search(r"productView|ProductView", h, re.I):
                        continue
                    t = a.get_text(" ", strip=True)
                    m = re.search(r"idx=(\d+)", h)
                    if not m:
                        continue
                    idx = m.group(1)
                    full = h if h.startswith("http") else BASE + h
                    all_products[idx] = {"url": full, "text": t[:200], "list": tag}
                    n += 1
                    if n <= 15:
                        print(" ", idx, t[:90])
                print("  products this page", n)
                # tables on list
                for ti, table in enumerate(soup.find_all("table")[:2]):
                    rows = []
                    for tr in table.find_all("tr"):
                        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                        if any(cells):
                            rows.append(cells)
                    print(f"  table{ti} rows={len(rows)}")
                    for row in rows[:5]:
                        print("   ", row[:8])
            except Exception as e:
                print("FAIL", e)

        print("\nTOTAL unique product idx", len(all_products))
        (RAW / "product_idx.json").write_text(
            __import__("json").dumps(all_products, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # detail sample
        for idx in list(all_products.keys())[:3]:
            url = all_products[idx]["url"]
            print("\n==== DETAIL", idx, url)
            page.goto(url, wait_until="commit", timeout=60000)
            page.wait_for_timeout(3000)
            html = page.content()
            (RAW / f"detail_{idx}.html").write_text(html, encoding="utf-8", errors="replace")
            soup = BeautifulSoup(html, "html.parser")
            print("title", page.title())
            for table in soup.find_all("table")[:3]:
                for tr in table.find_all("tr"):
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if len(cells) >= 2 and any(cells):
                        print(" ", cells[0][:40], "=>", " | ".join(cells[1:])[:100])
            # tech data lines
            text = soup.get_text("\n", strip=True)
            for line in text.splitlines():
                if re.search(r"Sensor|Resolution|fps|Pixel|Interface|IMX|GigE|USB|CXP", line, re.I):
                    if 3 < len(line) < 120:
                        print(" line:", line)

        browser.close()


if __name__ == "__main__":
    main()
