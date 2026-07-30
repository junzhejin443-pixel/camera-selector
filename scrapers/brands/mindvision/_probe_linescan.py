"""Probe MindVision WP categories for line-scan products."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests

BASE = "https://www.mindvision.com.cn"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "mindvision"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)


def get(url: str, tries: int = 5, **kwargs):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, timeout=90, **kwargs)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"status {r.status_code}")
        except Exception as e:
            last = e
            import time

            time.sleep(1.5 + i)
    raise RuntimeError(f"GET fail {url}: {last}")


def main() -> None:
    # categories
    r = get(f"{BASE}/wp-json/wp/v2/categories", params={"per_page": 100})
    cats = r.json()
    (OUT / "wp_categories.json").write_text(
        json.dumps(cats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("categories", len(cats))
    for c in cats:
        name = c.get("name") or ""
        if re.search(r"线|面阵|相机|工业|scan|line|area", name, re.I):
            print(
                f"  id={c['id']:5} count={c.get('count')} parent={c.get('parent')} {name} slug={c.get('slug')}"
            )

    # try posts with line-related categories
    for cid in [25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 23, 22, 21, 20]:
        try:
            rr = get(
                f"{BASE}/wp-json/wp/v2/posts",
                params={
                    "categories": cid,
                    "per_page": 5,
                    "page": 1,
                    "_fields": "id,link,title",
                },
            )
            total = rr.headers.get("X-WP-Total")
            items = rr.json()
            if items or (total and total != "0"):
                titles = [
                    (x.get("title") or {}).get("rendered", "")[:40] for x in items[:3]
                ]
                print(f"cid={cid} total={total} n={len(items)} {titles}")
        except Exception as e:
            print(f"cid={cid} ERR {e}")

    # search site for line scan
    for path in [
        "/product-category/",
        "/archives/category/",
        "/?s=%E7%BA%BF%E9%98%B5",
        "/category/line-scan/",
    ]:
        try:
            rr = get(BASE + path)
            print("page", path, rr.status_code, len(rr.content), rr.url[:80])
        except Exception as e:
            print("page", path, e)


if __name__ == "__main__":
    main()
