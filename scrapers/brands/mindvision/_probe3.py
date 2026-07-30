import json
import time

import requests
from bs4 import BeautifulSoup

s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/120", "Accept": "application/json"})


def get(url):
    for i in range(5):
        try:
            r = s.get(url, timeout=120)
            if r.status_code == 200:
                return r
            print("status", r.status_code)
        except Exception as e:
            print("retry", i + 1, e)
            time.sleep(2 + i)
    raise RuntimeError(url)


r = get(
    "https://www.mindvision.com.cn/wp-json/wp/v2/posts"
    "?categories=24&per_page=3&page=1&_fields=id,link,title,content"
)
print("total", r.headers.get("X-WP-Total"))
for p in r.json():
    title = p["title"]["rendered"]
    html = p["content"]["rendered"]
    print("====", p["id"], title, "html", len(html))
    soup = BeautifulSoup(html, "html.parser")
    pairs = {}
    for tr in soup.select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        if len(cells) >= 2:
            k = cells[0].replace("：", ":").rstrip(":").strip()
            v = cells[1].strip()
            pairs[k] = v
            print(" ", k, "=>", v)
    if not pairs:
        print(" no table, text snippet:")
        print(soup.get_text("\n", strip=True)[:800])
