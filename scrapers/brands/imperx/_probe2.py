"""Deep probe Imperx camera-selector SPA for data JSON."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "imperx_probe"
BASE = "https://imperx.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
)


def main() -> None:
    r = S.get(f"{BASE}/wp-content/uploads/camera-pages/", timeout=40)
    print("selector", r.status_code, len(r.text))
    (OUT / "selector.html").write_text(r.text, encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(r.text, "html.parser")
    for sc in soup.find_all("script", src=True):
        print("script", sc["src"])
    for sc in soup.find_all("script"):
        t = sc.string or ""
        if len(t) > 50:
            print("inline len", len(t), t[:200].replace("\n", " "))
            (OUT / "selector_inline.js").write_text(t, encoding="utf-8", errors="ignore")
    # asset guesses
    for path in [
        "/wp-content/uploads/camera-pages/cameras.json",
        "/wp-content/uploads/camera-pages/data.json",
        "/wp-content/uploads/camera-pages/data/cameras.json",
        "/wp-content/uploads/camera-pages/js/cameras.json",
        "/wp-content/uploads/camera-pages/app.js",
        "/wp-content/uploads/camera-pages/main.js",
        "/wp-content/uploads/camera-pages/static/js/main.js",
        "/wp-content/uploads/camera-pages/asset-manifest.json",
        "/wp-content/uploads/camera-pages/manifest.json",
        "/wp-content/uploads/camera-pages/index.html",
    ]:
        u = BASE + path
        try:
            rr = S.get(u, timeout=25)
            print(rr.status_code, len(rr.content), (rr.headers.get("content-type") or "")[:40], path)
            if rr.status_code == 200 and len(rr.content) > 100:
                name = re.sub(r"[^\w]+", "_", path)
                (OUT / f"a_{name}").write_bytes(rr.content[:2_000_000])
                if "json" in (rr.headers.get("content-type") or "") or rr.content[:1] in (
                    b"{",
                    b"[",
                ):
                    try:
                        data = rr.json()
                        print("  json", type(data).__name__)
                        if isinstance(data, list):
                            print("  len", len(data), list(data[0].keys())[:20] if data else None)
                        elif isinstance(data, dict):
                            print("  keys", list(data.keys())[:20])
                    except Exception as e:
                        print("  json fail", e)
        except Exception as e:
            print("ERR", path, e)

    # parse HTML for script bundles
    text = r.text
    for m in re.findall(r'src=["\']([^"\']+)["\']', text):
        print("src", m)
        if m.startswith("http"):
            u = m
        elif m.startswith("/"):
            u = BASE + m
        else:
            u = f"{BASE}/wp-content/uploads/camera-pages/{m}"
        try:
            rr = S.get(u, timeout=30)
            print("  ", rr.status_code, len(rr.content), u[-80:])
            if rr.status_code == 200 and len(rr.content) > 500:
                (OUT / ("js_" + re.sub(r"[^\w]+", "_", m)[-50:])).write_bytes(rr.content[:3_000_000])
                # find json urls in js
                hits = re.findall(
                    r"[\"']([^\"']*(?:camera|data|json|api)[^\"']*)[\"']",
                    rr.text,
                    re.I,
                )
                print("  path hits", list(dict.fromkeys(hits))[:30])
        except Exception as e:
            print("  ERR", e)

    # also cmos page for tables
    for path in ["/cmos-cameras/", "/ccd-cameras/", "/ip67-cameras/", "/swir/"]:
        u = f"https://www.imperx.com{path}"
        rr = S.get(u, timeout=40)
        print("\nPAGE", path, rr.status_code, len(rr.text))
        soup = BeautifulSoup(rr.text, "html.parser")
        tables = soup.find_all("table")
        print(" tables", len(tables))
        for i, t in enumerate(tables[:2]):
            rows = t.find_all("tr")
            print(f"  t{i} rows={len(rows)}")
            if rows:
                print("   ", [c.get_text(" ", strip=True)[:25] for c in rows[0].find_all(["th", "td"])][:10])
            if len(rows) > 1:
                print("   ", [c.get_text(" ", strip=True)[:25] for c in rows[1].find_all(["th", "td"])][:10])
        models = set(re.findall(r"\b(?:C|T|B)\d{3,5}[A-Z0-9\-]*", rr.text))
        print("  models", len(models), list(models)[:12])
        links = [
            (a.get_text(" ", strip=True)[:40], a["href"][:100])
            for a in soup.find_all("a", href=True)
            if re.search(r"cheetah|tiger|bobcat|camera|c\d{3,}", a["href"] + a.get_text(), re.I)
        ]
        for t, h in links[:15]:
            print("  ", t, "->", h)


if __name__ == "__main__":
    main()
