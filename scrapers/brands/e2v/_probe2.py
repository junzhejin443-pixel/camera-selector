"""Parse UNiiQA+ / ELiiXA+ product finder tables for e2v line cameras."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import time

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "e2v"
OUT.mkdir(parents=True, exist_ok=True)

URLS = {
    "uniiqa": "https://www.teledynevisionsolutions.com/products/uniiqa-plus/",
    "eliixa": "https://www.teledynevisionsolutions.com/products/eliixa-plus/",
    "octoplus": "https://www.teledynevisionsolutions.com/products/octoplus/",
}


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        for name, url in URLS.items():
            print("===", name, url, flush=True)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=120000)
            except Exception as e:
                print("  goto fail", e)
                continue
            time.sleep(6)
            for _ in range(30):
                page.mouse.wheel(0, 3000)
                time.sleep(0.1)
            time.sleep(1)
            html = page.content()
            (OUT / f"{name}_page.html").write_text(
                html[:800000], encoding="utf-8", errors="replace"
            )
            raw_rows = page.evaluate(
                """() => {
                const out = [];
                document.querySelectorAll('table tr').forEach(tr => {
                    const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                    if (cells.length >= 3) out.push(cells);
                });
                return out;
            }"""
            )
            print("  table rows", len(raw_rows))
            (OUT / f"{name}_rows.json").write_text(
                json.dumps(raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if raw_rows:
                print("  header", raw_rows[0][:10])
                for r in raw_rows[1:6]:
                    print("  sample", r[:8])
            # also model= links
            links = page.eval_on_selector_all(
                "a[href*='model=']", "els => els.map(e => ({t: e.innerText.trim(), h: e.href}))"
            )
            models = []
            for L in links:
                m = re.search(r"model=([^&]+)", L["h"])
                if m:
                    models.append((m.group(1), L["t"][:60], L["h"].split("#")[0]))
            # unique by code
            seen = {}
            for code, t, h in models:
                seen[code] = (t, h)
            print("  model links", len(seen))
            for code, (t, h) in list(seen.items())[:12]:
                print(f"    {code} | {t}")
            (OUT / f"{name}_models.json").write_text(
                json.dumps(
                    [{"model": k, "title": v[0], "url": v[1]} for k, v in seen.items()],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        browser.close()


if __name__ == "__main__":
    main()
