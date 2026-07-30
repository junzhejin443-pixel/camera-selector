"""Fetch one Brigates detail page and print table structure."""
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "brigates"
RAW.mkdir(parents=True, exist_ok=True)
URL = "https://www.brigates.com/products/gaosutdixianzhenxiangji/105.html"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    )
    page.goto(URL, wait_until="commit", timeout=90000)
    page.wait_for_timeout(5000)
    html = page.content()
    print("title", page.title(), "len", len(html))
    (RAW / "detail_105.html").write_text(html, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    for ti, table in enumerate(soup.find_all("table")):
        print(f"\n=== table {ti} ===")
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                print(cells)
    # also look for .parameter etc
    for sel in [".pro-parameter", ".parameter", ".specs", ".product-info", ".content", "article"]:
        els = soup.select(sel)
        if els:
            print(sel, len(els), els[0].get_text(" ", strip=True)[:200])
    browser.close()
