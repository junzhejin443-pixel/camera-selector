"""Probe Basler website for product list APIs and model links."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "basler_probe"
OUT.mkdir(parents=True, exist_ok=True)

INTERESTING_BODY = re.compile(
    r"aca|a2A|boA|puA|sensor|resolution|frame.?rate|product", re.I
)


def main() -> None:
    api_hits: list[dict] = []
    model_links: set[str] = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        )

        def on_response(resp) -> None:
            u = resp.url
            ct = resp.headers.get("content-type", "")
            if resp.status != 200:
                return
            if not (
                "json" in ct
                or "algolia" in u
                or "contentful" in u
                or "/api/" in u
                or "graphql" in u
            ):
                return
            try:
                body = resp.text()
            except Exception:
                return
            hit = {
                "url": u,
                "content_type": ct,
                "len": len(body),
                "interesting": bool(INTERESTING_BODY.search(body)),
            }
            api_hits.append(hit)
            if hit["interesting"] and len(body) < 2_000_000:
                safe = re.sub(r"[^\w.-]+", "_", u)[:120]
                (OUT / f"api_{safe}.json").write_text(body, encoding="utf-8")
                print("SAVED", u[:160], "len", len(body))

        page.on("response", on_response)

        start_urls = [
            "https://www.baslerweb.com/en/cameras/area-scan-cameras/#products",
            "https://www.baslerweb.com/en/cameras/?interface=GigE#products",
            "https://www.baslerweb.com/en/cameras/ace2/#products",
            "https://www.baslerweb.com/en/cameras/ace/#products",
        ]
        for url in start_urls:
            print("GOTO", url)
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            time.sleep(5)
            for _ in range(10):
                page.mouse.wheel(0, 1800)
                time.sleep(0.6)
            hrefs = page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.href)",
            )
            for h in hrefs:
                if re.search(r"(aca|a2A|boA|puA|daA|meA)", h, re.I):
                    model_links.add(h)
            print("  model-like links so far", len(model_links))

        # Try a known model page pattern
        for probe in [
            "https://www.baslerweb.com/en/shop/aca2440-75um/",
            "https://www.baslerweb.com/en/cameras/area-scan-cameras/aca2440-75um/",
            "https://docs.baslerweb.com/aca2440-75um",
        ]:
            print("PROBE", probe)
            try:
                r = page.goto(probe, wait_until="domcontentloaded", timeout=60000)
                print("  status", r.status if r else None, "final", page.url)
                time.sleep(2)
                title = page.title()
                print("  title", title)
                text = page.inner_text("body")[:2500]
                (OUT / "page_sample.txt").write_text(
                    f"URL={page.url}\nTITLE={title}\n\n{text}", encoding="utf-8"
                )
                if r and r.status and r.status < 400:
                    break
            except Exception as e:
                print("  err", e)

        browser.close()

    (OUT / "api_index.json").write_text(
        json.dumps(api_hits, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT / "model_links.json").write_text(
        json.dumps(sorted(model_links), indent=2), encoding="utf-8"
    )
    print("model_links", len(model_links))
    for m in sorted(model_links)[:30]:
        print(" ", m)
    print("api interesting", sum(1 for h in api_hits if h["interesting"]))
    print("done ->", OUT)


if __name__ == "__main__":
    main()
