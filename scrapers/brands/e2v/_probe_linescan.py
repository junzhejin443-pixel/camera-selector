"""Probe Teledyne e2v line-scan sources (Model Finder + product pages)."""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "e2v"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

FINDER = (
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/"
    "?f4872=Line%20Scan"
)


def main() -> None:
    # product hub pages
    hubs = [
        "https://www.teledynevisionsolutions.com/products/uniiqa-plus/",
        "https://www.teledynevisionsolutions.com/products/eliixa-plus/",
        "https://www.teledynevisionsolutions.com/products/eliixa/",
        "https://www.teledynevisionsolutions.com/products/elite/",
        "https://www.teledyne-e2v.com/en-us/solutions/imaging",
        "https://www.teledynevisionsolutions.com/company/about-teledyne-vision-solutions/teledyne-e2v/",
    ]
    for url in hubs:
        try:
            r = S.get(url, timeout=50, allow_redirects=True)
            print("HUB", r.status_code, len(r.content), r.url[:100])
            if r.status_code == 200:
                safe = re.sub(r"[^\w\-]+", "_", url)[-60:]
                (OUT / f"hub_{safe}.html").write_text(
                    r.text[:300000], encoding="utf-8", errors="replace"
                )
                soup = BeautifulSoup(r.text, "html.parser")
                print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
                for a in soup.find_all("a", href=True):
                    t = a.get_text(" ", strip=True)
                    h = a["href"]
                    if re.search(
                        r"uniiqa|eliixa|elite|line.?scan|e2v|camera", t + h, re.I
                    ) and len(t) < 60:
                        print(f"  [{t[:45]}] {h[:110]}")
        except Exception as e:
            print("HUB fail", url, e)

    # Model Finder via Playwright — filter line scan, look for e2v families
    print("\n[finder]", FINDER, flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        page.goto(FINDER, wait_until="domcontentloaded", timeout=120000)
        time.sleep(7)
        for _ in range(50):
            page.mouse.wheel(0, 4000)
            time.sleep(0.12)
        time.sleep(2)
        raw_rows = page.evaluate(
            """() => {
            const out = [];
            document.querySelectorAll('table tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                if (cells.length >= 5) out.push(cells);
            });
            return out;
        }"""
        )
        (OUT / "finder_linescan_rows.json").write_text(
            json.dumps(raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("rows", len(raw_rows))
        if raw_rows:
            print("header", raw_rows[0])
        lines = Counter()
        e2v_rows = []
        for cells in raw_rows[1:]:
            first = (cells[0] or "").split("\n")[0].strip()
            lines[first] += 1
            blob = " ".join(cells)
            if re.search(
                r"uniiqa|eliixa|eliya|e2v|octoplus|elite", blob, re.I
            ):
                e2v_rows.append(cells)
        print("product lines top:")
        for k, v in lines.most_common(40):
            print(f"  {v:3d} {k}")
        print("e2v-like rows", len(e2v_rows))
        for c in e2v_rows[:15]:
            print(" ", c[:7])
        browser.close()


if __name__ == "__main__":
    main()
