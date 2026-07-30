"""Deeper parse of Gpixel product HTML structure."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "gpixel"

files = [
    "probe_product_tabulation-1111_html.html",
    "probe_pro_details_11123_html.html",
    "probe_pro_details_11121_html.html",
    "probe_pro_details_11302_html.html",
]


def analyze(path: Path) -> None:
    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    print("\n====", path.name, "len", len(html))

    # class frequency
    classes = []
    for tag in soup.find_all(True):
        for c in tag.get("class") or []:
            classes.append(c)
    print("top classes", Counter(classes).most_common(25))

    # product names from list
    gl_models = sorted(set(re.findall(r"\b(GL[A-Z0-9\-]+|GIR[A-Z0-9\-]+)\b", html)))
    print("models found", gl_models)

    # pro_details links with text
    pairs = []
    for a in soup.find_all("a", href=True):
        if "pro_details_" in a["href"]:
            t = a.get_text(" ", strip=True)
            if t and re.search(r"GL|GIR", t, re.I):
                pairs.append((a["href"], t[:60]))
    print("GL/GIR product links", len(pairs))
    for p in pairs:
        print(" ", p)

    # look for parameter / key-value patterns in text blocks
    text = soup.get_text("\n", strip=True)
    # resolution patterns
    for pat in [
        r"Resolution[^\n]{0,40}\n([^\n]+)",
        r"Pixel[^\n]{0,40}\n([^\n]+)",
        r"Line\s*Rate[^\n]{0,40}\n([^\n]+)",
        r"Shutter[^\n]{0,40}\n([^\n]+)",
    ]:
        ms = re.findall(pat, text, re.I)
        if ms:
            print("pat", pat[:30], "->", ms[:5])

    # divs with data attributes
    for el in soup.find_all(attrs={"data-title": True})[:5]:
        print("data-title", el.get("data-title"), el.get_text(" ", strip=True)[:80])

    # find list items that look like specs
    for sel in [".list", ".param", ".specs", ".pro_text", ".pro_info", ".details", "ul.pro", ".table"]:
        els = soup.select(sel)
        if els:
            print("sel", sel, "count", len(els), "sample", els[0].get_text(" ", strip=True)[:120])

    # any <li> containing µm or kHz
    hits = []
    for li in soup.find_all(["li", "p", "div", "span"]):
        t = li.get_text(" ", strip=True)
        if re.search(r"kHz|µm|μm|line rate|resolution", t, re.I) and 5 < len(t) < 120:
            hits.append(t)
    print("spec-like snippets", len(hits))
    for h in hits[:20]:
        print("  ·", h)

    # check if content loaded via API
    apis = re.findall(r"['\"](/[a-zA-Z0-9_/\-\.]+(?:api|ajax|json)[^'\"]*)['\"]", html, re.I)
    apis += re.findall(r"url\s*:\s*['\"]([^'\"]+)['\"]", html)
    apis += re.findall(r"\.get\(['\"]([^'\"]+)['\"]", html)
    print("api-ish", list(dict.fromkeys(apis))[:15])


for f in files:
    p = RAW / f
    if p.exists():
        analyze(p)
    else:
        print("missing", f)
