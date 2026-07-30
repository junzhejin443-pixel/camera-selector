"""Retry Brigates with load state commit + homepage warm-up."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "brigates"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.brigates.com"

CATS = [
    ("tdi_sensor", f"{BASE}/products/chaogaozhenlutuxiangchuanganqi/"),
    ("xray_line_sensor", f"{BASE}/products/xguangxianzhenchuanganqi/"),
    ("xray_line_module", f"{BASE}/products/xshexianxianzhentanceqi/"),
    ("tdi_camera", f"{BASE}/products/gaosutdixianzhenxiangji/"),
    ("tdi_camera_131", f"{BASE}/products/gaosutdixianzhenxiangji/131.html"),
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="zh-CN",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            extra_http_headers={"Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"},
        )
        page = ctx.new_page()
        page.set_default_timeout(90000)

        print("warm home...")
        page.goto(BASE + "/", wait_until="commit", timeout=90000)
        page.wait_for_timeout(3000)
        print("home ok", page.title()[:60], len(page.content()))

        for tag, url in CATS:
            print("\n====", tag, url)
            try:
                page.goto(url, wait_until="commit", timeout=90000)
                page.wait_for_timeout(4000)
                # try scroll
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(1000)
                html = page.content()
                print("  title", page.title()[:80], "len", len(html), "url", page.url)
                (RAW / f"cat_{tag}.html").write_text(html, encoding="utf-8", errors="replace")
                soup = BeautifulSoup(html, "html.parser")
                # product links
                for a in soup.find_all("a", href=True):
                    href, text = a["href"], a.get_text(" ", strip=True)
                    if re.search(r"\d+\.html", href) or (
                        text and re.search(r"[A-Z]{1,5}\d|BG|TDI|线|BGT|RX", text, re.I)
                    ):
                        if "product" in href or re.search(r"\d+\.html", href):
                            print("  link", href, "|", text[:80])
                # tables
                for ti, table in enumerate(soup.find_all("table")[:2]):
                    rows = [
                        [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                        for tr in table.find_all("tr")
                    ]
                    rows = [r for r in rows if any(r)]
                    print(f"  table{ti} n={len(rows)}")
                    for row in rows[:10]:
                        print("   ", row[:6])
                # model-like text
                text = soup.get_text("\n", strip=True)
                models = re.findall(r"\b[A-Z]{2,6}[-_]?\d{2,}[A-Z0-9\-]*\b", text)
                print("  model-like", sorted(set(models))[:30])
            except Exception as e:
                print("  FAIL", type(e).__name__, e)
        browser.close()


if __name__ == "__main__":
    main()
