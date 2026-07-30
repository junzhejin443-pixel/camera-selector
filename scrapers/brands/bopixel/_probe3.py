"""Deep inspect BOPIXEL series HTML for product data source."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "bopixel"


def inspect(path: Path) -> None:
    html = path.read_text(encoding="utf-8", errors="replace")
    print("=" * 60, path.name, "len", len(html))
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S | re.I)
    print("scripts", len(scripts))
    for i, s in enumerate(scripts):
        if len(s) < 80:
            continue
        if any(
            k in s.lower()
            for k in ("product", "model", "param", "spec", "list", "json", "table", "ajax", "api")
        ):
            print(f"--- script {i} len={len(s)}")
            print(s[:2000])
            print("---")

    for m in re.finditer(r"https?://[^\s\"']+|/[a-zA-Z0-9_\-./]+\.(?:json|php|ashx|do)", html):
        u = m.group(0)
        if any(k in u.lower() for k in ("api", "ajax", "product", "json", "list", "upload")):
            if len(u) < 150:
                print("url", u)

    soup = BeautifulSoup(html, "html.parser")
    for img in soup.find_all("img"):
        src = img.get("src") or ""
        if any(k in src.lower() for k in ("upload", "product", "speed", "cxp", "camera", "uploads")):
            print("img", src[:140], "|", (img.get("alt") or "")[:40])

    # content boxes
    for sel in [
        ".product-detail",
        ".product_detail",
        ".detail",
        ".content",
        ".pro-con",
        ".pro_con",
        ".main",
        "#content",
        ".right",
        ".article",
        ".textbox",
        ".desc",
    ]:
        els = soup.select(sel)
        if els:
            t = els[0].get_text("\n", strip=True)
            print(f"sel {sel} n={len(els)} textlen={len(t)}")
            print(t[:1500])
            print("---")

    # any BC- model in whole html
    models = re.findall(r"BC[-_A-Za-z0-9()]{4,40}|BH[-_A-Za-z0-9()]{4,40}|BO[-_A-Za-z0-9()]{4,40}", html)
    print("model hits", sorted(set(models))[:50])

    # data attributes
    for el in soup.find_all(attrs={"data-src": True})[:10]:
        print("data-src", el.get("data-src"))


def main() -> None:
    for name in [
        "series_196.html",
        "series_197.html",
        "series_1035.html",
        "series_722.html",
        "product-high-speed.html",
    ]:
        p = OUT / name
        if p.exists():
            inspect(p)


if __name__ == "__main__":
    main()
