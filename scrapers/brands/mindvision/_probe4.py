import re
import time

import requests
from bs4 import BeautifulSoup

s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/120"})


def get(url):
    for i in range(5):
        try:
            r = s.get(url, timeout=120)
            print("got", r.status_code, url, len(r.text))
            if r.status_code == 200 and len(r.text) > 1000:
                return r
        except Exception as e:
            print("retry", i + 1, e)
            time.sleep(2 + i)
    raise RuntimeError(url)


# list ids only
r = get(
    "https://www.mindvision.com.cn/wp-json/wp/v2/posts"
    "?categories=24&per_page=5&page=1&_fields=id,link,title"
)
posts = r.json()
print("total", r.headers.get("X-WP-Total"))
for p in posts:
    pid = p["id"]
    title = p["title"]["rendered"]
    link = p["link"]
    print("====", pid, title, link)
    page = get(link)
    soup = BeautifulSoup(page.text, "html.parser")
    pairs = {}
    for tr in soup.select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        if len(cells) >= 2:
            k = cells[0].replace("：", ":").replace(":", "").strip()
            v = cells[1].strip()
            if k and v and len(k) < 30:
                pairs[k] = v
    print(" pairs", len(pairs))
    for k, v in list(pairs.items())[:20]:
        print(" ", k, "=>", v)
    # model in title
    m = re.search(r"(MV-[A-Z0-9\-]+)", title, re.I)
    print(" model", m.group(1) if m else None)
    time.sleep(1)
