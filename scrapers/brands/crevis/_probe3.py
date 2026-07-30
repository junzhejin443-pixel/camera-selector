"""Discover all vision camera subcategory list URLs and products."""
from __future__ import annotations

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "crevis"
BASE = "https://www.crevis.co.kr"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    )
    page.goto(f"{BASE}/Product/productListD2?depth1=2", wait_until="commit", timeout=60000)
    page.wait_for_timeout(4000)
    html = page.content()
    (RAW / "list_vision_root.html").write_text(html, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    # find all depth3 under vision
    links = set()
    for a in soup.find_all("a", href=True):
        h = a["href"]
        t = a.get_text(" ", strip=True)
        if "productListD3" in h and "depth1=2" in h.replace("&amp;", "&"):
            links.add((h.replace("&amp;", "&"), t[:60]))
        if "productListD3" in h and "depth2=" in h:
            links.add((h.replace("&amp;", "&"), t[:60]))
    print("subcats", len(links))
    for h, t in sorted(links):
        print(h, "|", t)

    # also open std10 and collect all productListD3 with depth3
    page.goto(
        f"{BASE}/Product/productListD3?depth1=2&depth2=10",
        wait_until="commit",
        timeout=60000,
    )
    page.wait_for_timeout(3500)
    html = page.content()
    soup = BeautifulSoup(html, "html.parser")
    print("\n-- on std10 page --")
    for a in soup.find_all("a", href=True):
        h = a["href"].replace("&amp;", "&")
        t = a.get_text(" ", strip=True)
        if "productListD3" in h:
            print(h, "|", t[:50])
    browser.close()
