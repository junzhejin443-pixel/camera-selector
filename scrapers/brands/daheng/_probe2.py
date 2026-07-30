import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "daheng_probe"
OUT.mkdir(parents=True, exist_ok=True)
s = requests.Session()
s.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

# English cameras hub
hub = s.get("https://en.daheng-imaging.com/list-1-1.html", timeout=60)
print("hub", hub.status_code, len(hub.text))
(OUT / "en_hub.html").write_text(hub.text, encoding="utf-8", errors="ignore")
soup = BeautifulSoup(hub.text, "html.parser")
links = []
for a in soup.find_all("a", href=True):
    href = a["href"]
    text = a.get_text(" ", strip=True)
    if any(
        k in (href + text).lower()
        for k in ["mer", "mars", "venus", "camera", "list-", "catid"]
    ):
        if href.startswith("/"):
            href = "https://en.daheng-imaging.com" + href
        elif href.startswith("index.php") or href.startswith("?"):
            href = "https://en.daheng-imaging.com/" + href.lstrip("/")
        links.append((text[:60], href))
print("candidate links", len(links))
for t, h in links[:40]:
    print(t, "->", h)

# Try category lists that look like series
catids = set(re.findall(r"catid=(\d+)", hub.text))
print("catids", sorted(catids, key=int))

# Also scrape each list-N-1 and lists pages
series_urls = sorted(
    set(
        re.findall(
            r"https://en\.daheng-imaging\.com/(?:list-\d+-\d+\.html|index\.php\?[^\"'\\s>]+)",
            hub.text,
        )
    )
)
print("series_urls", len(series_urls))
for u in series_urls[:30]:
    print(" ", u)
