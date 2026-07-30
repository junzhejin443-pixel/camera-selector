from pathlib import Path
import re
import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pco"
BASE = "https://www.excelitas.com"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0"


def main() -> None:
    urls = set()
    for cat in [
        "scientific-cameras",
        "high-speed-cameras",
        "industrial-cameras",
        "intensified-cameras",
        "pco",
    ]:
        r = SESSION.get(f"{BASE}/product-category/{cat}", timeout=50)
        (OUT / f"cat_{cat}.html").write_text(r.text, encoding="utf-8", errors="replace")
        hrefs = re.findall(r'href="([^"]+)"', r.text)
        prods = sorted(set(h for h in hrefs if "/product/" in h and "category" not in h))
        print(cat, len(prods))
        for h in prods:
            print(" ", h)
            if h.startswith("http"):
                urls.add(h.split("?")[0].rstrip("/") + "/")
            else:
                urls.add(BASE + h.split("?")[0].rstrip("/") + "/")

    # filter
    skip = re.compile(
        r"software|accessories|support|adapter|scheimpflug|online-tools|hsr|horizon",
        re.I,
    )
    cleaned = sorted(u for u in urls if not skip.search(u))
    print("CLEANED", len(cleaned))
    for u in cleaned:
        print(u)
    (OUT / "product_urls.json").write_text(
        __import__("json").dumps(cleaned, indent=2), encoding="utf-8"
    )

    # sample industrial page cards text
    html = (OUT / "cat_industrial-cameras.html").read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        if "/product/pco" in a["href"]:
            print("card", a.get_text(" ", strip=True)[:60], a["href"])


if __name__ == "__main__":
    main()
