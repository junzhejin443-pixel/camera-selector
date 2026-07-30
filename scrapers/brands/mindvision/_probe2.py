import json
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

s = requests.Session()
s.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }
)


def get(url, tries=4):
    for i in range(tries):
        try:
            r = s.get(url, timeout=90)
            r.raise_for_status()
            return r
        except Exception as e:
            print("retry", i + 1, url[:80], e)
            time.sleep(2 + i * 2)
    raise RuntimeError("failed " + url)


# list lightweight
url = (
    "https://www.mindvision.com.cn/wp-json/wp/v2/posts"
    "?categories=24&per_page=5&page=1&_fields=id,link,title,content"
)
r = get(url)
print("total", r.headers.get("X-WP-Total"), "pages", r.headers.get("X-WP-TotalPages"))
d = r.json()
print("n", len(d))
p = d[0]
print("title", p["title"]["rendered"])
html = p["content"]["rendered"]
soup = BeautifulSoup(html, "html.parser")
for tr in soup.select("table tr")[:25]:
    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
    print("T", cells)

Path("scrapers/storage/raw/mindvision_probe/sample_post.json").write_text(
    json.dumps(p, ensure_ascii=False)[:50000], encoding="utf-8"
)
print("ok")
