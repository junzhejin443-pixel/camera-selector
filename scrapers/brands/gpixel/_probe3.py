"""Extract exact parameter HTML structure from Gpixel detail pages."""
from pathlib import Path
from bs4 import BeautifulSoup
import re

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "gpixel"
html = (RAW / "probe_pro_details_11123_html.html").read_text(encoding="utf-8", errors="replace")
soup = BeautifulSoup(html, "html.parser")

# print all p1/p2 pairs
pairs = []
for p1 in soup.select(".p1"):
    p2 = p1.find_next_sibling(class_="p2")
    if not p2:
        # maybe parent structure
        parent = p1.parent
        p2 = parent.select_one(".p2") if parent else None
    label = p1.get_text(" ", strip=True)
    val = p2.get_text(" ", strip=True) if p2 else None
    pairs.append((label, val, p1.parent.name if p1.parent else None, p1.parent.get("class") if p1.parent else None))

print("p1 count", len(soup.select(".p1")))
print("p2 count", len(soup.select(".p2")))
print("ll count", len(soup.select(".ll")))
print("fbd count", len(soup.select(".fbd")))

# print structure around first p1
p1 = soup.select_one(".p1")
if p1:
    # walk up
    node = p1
    for _ in range(5):
        if node is None:
            break
        print("node", node.name, node.get("class"), "text[:40]", node.get_text(" ", strip=True)[:40])
        node = node.parent
    # print sibling HTML snippet
    parent = p1.parent
    if parent and parent.parent:
        print("grandparent html snippet:")
        print(str(parent.parent)[:1500])

# also try all .ll blocks
print("\n=== .ll blocks ===")
for i, ll in enumerate(soup.select(".ll")[:30]):
    print(i, ll.get_text(" | ", strip=True)[:120])

# fbd
print("\n=== .fbd ===")
for i, el in enumerate(soup.select(".fbd")[:30]):
    print(i, el.get_text(" | ", strip=True)[:120])
