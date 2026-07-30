"""List line-scan posts and sample one product table."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.mindvision.com.cn"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "mindvision"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 Chrome/120",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)


def get(url: str, tries: int = 5, **kwargs):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, timeout=100, **kwargs)
            if r.status_code == 200:
                return r
            last = RuntimeError(r.status_code)
        except Exception as e:
            last = e
            time.sleep(1.5 + i)
    raise RuntimeError(last)


def main() -> None:
    items: list[dict] = []
    for page in range(1, 5):
        r = get(
            f"{BASE}/wp-json/wp/v2/posts",
            params={
                "categories": 25,
                "per_page": 50,
                "page": page,
                "_fields": "id,link,title,categories",
            },
        )
        chunk = r.json()
        print("page", page, "total", r.headers.get("X-WP-Total"), "n", len(chunk))
        if not chunk:
            break
        items.extend(chunk)
        if len(chunk) < 50:
            break

    r = get(
        f"{BASE}/wp-json/wp/v2/posts",
        params={
            "categories": 129,
            "per_page": 20,
            "_fields": "id,link,title,categories",
        },
    )
    ir = r.json()
    print("IR129", r.headers.get("X-WP-Total"), len(ir))
    seen = {x["id"] for x in items}
    for x in ir:
        if x["id"] not in seen:
            items.append(x)
            seen.add(x["id"])

    # also subcats that might not all be under 25 assignment
    for cid in (58, 59, 60, 131, 133):
        r = get(
            f"{BASE}/wp-json/wp/v2/posts",
            params={
                "categories": cid,
                "per_page": 50,
                "_fields": "id,link,title,categories",
            },
        )
        chunk = r.json()
        print(f"sub {cid} total={r.headers.get('X-WP-Total')} n={len(chunk)}")
        for x in chunk:
            if x["id"] not in seen:
                items.append(x)
                seen.add(x["id"])
                print("  +", (x.get("title") or {}).get("rendered"))

    print("unique", len(items))
    (OUT / "line_post_index.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for x in items:
        print(x["id"], (x.get("title") or {}).get("rendered"), x.get("link"))

    # sample first 2 product pages
    for post in items[:2]:
        url = post["link"]
        html = get(url).text
        (OUT / f"line_sample_{post['id']}.html").write_text(
            html[:400000], encoding="utf-8", errors="replace"
        )
        print("=== sample", post["id"], url)
        soup = BeautifulSoup(html, "html.parser")
        for table in soup.select("table")[:2]:
            for tr in table.find_all("tr")[:20]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
                if len(cells) >= 2:
                    print(f"  {cells[0][:40]} = {cells[1][:90]}")
            print("---")


if __name__ == "__main__":
    main()
