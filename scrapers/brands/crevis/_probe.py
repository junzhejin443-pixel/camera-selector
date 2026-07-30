"""Probe Crevis Korea site with Playwright."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "crevis"
RAW.mkdir(parents=True, exist_ok=True)

URLS = [
    "https://www.crevis.co.kr/",
    "https://www.crevis.co.kr/en/",
    "https://crevis.co.kr/",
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
        for url in URLS:
            print("\n====", url)
            try:
                page.goto(url, wait_until="commit", timeout=60000)
                page.wait_for_timeout(4000)
                html = page.content()
                print("final", page.url, "len", len(html), "title", page.title()[:80])
                safe = re.sub(r"[^\w\-]+", "_", url)[-40:]
                (RAW / f"pw_{safe}.html").write_text(html, encoding="utf-8", errors="replace")
                soup = BeautifulSoup(html, "html.parser")
                for a in soup.find_all("a", href=True):
                    t = a.get_text(" ", strip=True)
                    h = a["href"]
                    if re.search(
                        r"camera|vision|product|카메라|비전|GigE|USB|line|productList|Product",
                        h + " " + t,
                        re.I,
                    ):
                        print(" ", h[:100], "|", t[:60])
            except Exception as e:
                print("FAIL", type(e).__name__, e)
        browser.close()


if __name__ == "__main__":
    main()
