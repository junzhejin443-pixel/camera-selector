"""Probe Baumer.com via Playwright (requests blocked by Cloudflare)."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "baumer_probe"
OUT.mkdir(parents=True, exist_ok=True)

STARTS = [
    "https://www.baumer.com/us/en",
    "https://www.baumer.com/us/en/product-overview",
    "https://www.baumer.com/us/en/product-overview/industrial-cameras-image-processing",
    "https://www.baumer.com/us/en/product-finder",
    "https://www.baumer.com/ch/en",
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            locale="en-US",
        )
        page = ctx.new_page()
        api_hits: list[dict] = []

        def on_response(resp):
            u = resp.url
            ct = (resp.headers.get("content-type") or "").lower()
            if any(
                k in u.lower()
                for k in (
                    "product",
                    "camera",
                    "finder",
                    "search",
                    "api",
                    "graphql",
                    "solr",
                    "elastic",
                    "facade",
                )
            ):
                try:
                    body = resp.body()
                except Exception:
                    body = b""
                api_hits.append(
                    {
                        "url": u,
                        "status": resp.status,
                        "ct": ct,
                        "len": len(body),
                    }
                )
                if ("json" in ct or body[:1] in (b"{", b"[")) and len(body) > 200:
                    name = re.sub(r"[^\w]+", "_", u)[-80:]
                    (OUT / f"api_{name}.json").write_bytes(body[:2_000_000])
                    print("JSON", resp.status, len(body), u[:140])

        page.on("response", on_response)

        for u in STARTS:
            print("\n=== goto", u)
            try:
                page.goto(u, wait_until="domcontentloaded", timeout=60000)
                time.sleep(5)
            except Exception as e:
                print("goto fail", e)
                continue
            title = page.title()
            html = page.content()
            print("title", title[:100])
            print("url", page.url[:120], "len", len(html))
            slug = re.sub(r"[^\w]+", "_", u)[-50:]
            (OUT / f"page_{slug}.html").write_text(html, encoding="utf-8", errors="ignore")
            # collect camera-related links
            links = page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => ({t: (e.innerText||'').trim().slice(0,80), h: e.href}))",
            )
            cam_links = [
                x
                for x in links
                if re.search(
                    r"camera|vision|image.?process|CX|XP|VCX|VLXT|industrial",
                    (x.get("t") or "") + " " + (x.get("h") or ""),
                    re.I,
                )
            ]
            print("cam links", len(cam_links))
            for x in cam_links[:25]:
                print(" ", x.get("t"), "->", (x.get("h") or "")[:120])

        # if we found a good cameras hub, open it and wait
        hubs = [
            "https://www.baumer.com/us/en/product-overview/industrial-cameras-image-processing/c/100",
            "https://www.baumer.com/us/en/product-overview/industrial-cameras-image-processing/c/141",
            "https://www.baumer.com/us/en/product-overview/industrial-cameras-image-processing/cameras/c/141",
        ]
        # also scan saved homepage for category ids
        home = (OUT / "page_https_www_baumer_com_us_en.html")
        if not home.exists():
            # find any page html
            pages = list(OUT.glob("page_*.html"))
            home = pages[0] if pages else None
        if home and home.exists():
            text = home.read_text(encoding="utf-8", errors="ignore")
            for m in re.findall(r"/us/en/[^\"'\s]{10,120}", text):
                if re.search(r"camera|vision|image", m, re.I):
                    hubs.append("https://www.baumer.com" + m if m.startswith("/") else m)
        hubs = list(dict.fromkeys(hubs))
        print("\n=== hubs", len(hubs))
        for u in hubs[:15]:
            print(" try", u)
            try:
                page.goto(u, wait_until="networkidle", timeout=60000)
                time.sleep(4)
            except Exception as e:
                print("  fail", e)
                continue
            print("  title", page.title()[:80], "url", page.url[:100])
            html = page.content()
            (OUT / ("hub_" + re.sub(r"[^\w]+", "_", u)[-50:] + ".html")).write_text(
                html, encoding="utf-8", errors="ignore"
            )
            models = set(
                re.findall(
                    r"\b(?:VLXT|VCXG|VCXU|VLG|VLU|VQX|VGE|MXE|MXG|CX|XP|VCX)[A-Z0-9.\-]{2,}",
                    html,
                    re.I,
                )
            )
            print("  models-in-html", len(models), list(models)[:10])

        (OUT / "api_hits.json").write_text(
            json.dumps(api_hits, indent=2), encoding="utf-8"
        )
        print("\n=== api_hits", len(api_hits))
        for h in api_hits[:40]:
            print(h["status"], h["len"], h["ct"][:30], h["url"][:130])
        browser.close()


if __name__ == "__main__":
    main()
