import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pointgrey_probe"
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    )

    def on_resp(resp):
        u = resp.url
        if resp.status != 200:
            return
        if not any(
            x in u.lower()
            for x in [
                "api",
                "json",
                "search",
                "product",
                "model",
                "catalog",
                "graphql",
                "klevu",
                "algolia",
                "sitecore",
            ]
        ):
            return
        try:
            t = resp.text()
        except Exception:
            return
        if len(t) < 80:
            return
        safe = re.sub(r"[^\w.-]+", "_", u)[:140]
        (OUT / f"b_{safe}.json").write_text(t[:4000000], encoding="utf-8")
        print("HIT", u[:200], len(t), flush=True)

    page.on("response", on_resp)
    urls = [
        "https://www.teledynevisionsolutions.com/categories/cameras/2d-area-scan-cameras/",
        "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/",
        "https://www.teledynevisionsolutions.com/brands/flir/",
        "https://www.teledynevisionsolutions.com/en-us/learn/technical-product-support/iis/",
    ]
    for u in urls:
        print("GOTO", u, flush=True)
        try:
            page.goto(u, wait_until="domcontentloaded", timeout=70000)
            time.sleep(5)
            for _ in range(8):
                page.mouse.wheel(0, 2000)
                time.sleep(0.4)
            print(" title", page.title()[:100], flush=True)
            text = page.inner_text("body")[:1200]
            print(" body", text[:500].replace("\n", " | "), flush=True)
            links = page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.href)",
            )
            good = sorted(
                set(
                    l
                    for l in links
                    if any(
                        x in l.lower()
                        for x in [
                            "blackfly",
                            "grasshopper",
                            "oryx",
                            "chameleon",
                            "product",
                            "bfs-",
                            "bfl",
                        ]
                    )
                )
            )
            print(" links", len(good), flush=True)
            for l in good[:25]:
                print(" ", l, flush=True)
        except Exception as e:
            print(" err", e, flush=True)
    browser.close()
