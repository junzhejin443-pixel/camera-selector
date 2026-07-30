"""Probe BOPIXEL line-scan / TDI layui JSON endpoints."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.bopixel.com"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "bopixel"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 Chrome/122",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": f"{BASE}/product-high-thread.html",
    }
)


def main() -> None:
    candidates = [
        "/product-high-thread.html",
        "/product-speed-tdl-succession.html",
        "/product-high-tdi.html",
        "/product-line.html",
        "/product-high-line.html",
        "/product-tdi.html",
    ]
    for path in candidates:
        url = BASE + path
        # HTML page
        try:
            r = S.get(url, timeout=40, headers={"Accept": "text/html"})
            print(f"HTML {path} {r.status_code} {len(r.content)} {r.url[:80]}")
            if r.status_code == 200 and len(r.content) > 2000:
                safe = path.strip("/").replace("/", "_")
                (OUT / f"page_{safe}").write_text(
                    r.text[:200000], encoding="utf-8", errors="replace"
                )
                # find relation_id / table url
                for m in re.findall(
                    r"relation_id[=:]\s*['\"]?(\d+)|url:\s*['\"]([^'\"]+)['\"]|product-[a-z0-9\-]+\.html",
                    r.text,
                    re.I,
                ):
                    print("  hit", m)
                soup = BeautifulSoup(r.text, "html.parser")
                for a in soup.find_all("a", href=True)[:30]:
                    t = a.get_text(" ", strip=True)
                    if re.search(r"线阵|TDI|thread|line|系列", t + a["href"], re.I):
                        print(f"  a [{t[:40]}] {a['href'][:90]}")
        except Exception as e:
            print("HTML fail", path, e)

        # JSON table
        try:
            r = S.get(url, params={"page": 1, "limit": 50}, timeout=40)
            ct = r.headers.get("content-type", "")
            print(f"  JSON? {r.status_code} ct={ct[:40]} len={len(r.content)} head={r.text[:80]!r}")
            if r.text.strip().startswith("{"):
                data = r.json()
                (OUT / f"api_{path.strip('/').replace('.', '_')}.json").write_text(
                    json.dumps(data, ensure_ascii=False, indent=2)[:100000],
                    encoding="utf-8",
                )
                chunk = data.get("data") or []
                print(f"  count={data.get('count')} n={len(chunk) if isinstance(chunk, list) else type(chunk)}")
                if isinstance(chunk, list) and chunk:
                    print("  keys", list(chunk[0].keys()))
                    print("  sample", {k: chunk[0].get(k) for k in list(chunk[0])[:12]})
        except Exception as e:
            print("  json fail", e)

    # index page links
    r = S.get(f"{BASE}/product-index.html", timeout=40, headers={"Accept": "text/html"})
    print("index", r.status_code, len(r.content))
    if r.status_code == 200:
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            h = a["href"]
            if re.search(r"线阵|TDI|thread|tdl|line", t + h, re.I) and len(t) < 40:
                print(f"  [{t}] {h}")


if __name__ == "__main__":
    main()
