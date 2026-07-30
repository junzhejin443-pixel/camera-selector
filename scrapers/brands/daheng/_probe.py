import re
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "daheng_probe"
OUT.mkdir(parents=True, exist_ok=True)

s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"})

urls = [
    "https://www.daheng-imaging.com/list-100-1.html",
    "https://www.daheng-imaging.com/list-99-1.html",
    "https://www.daheng-imaging.com/list-101-1.html",
    "https://www.daheng-imaging.com/list-170-1.html",
    "https://www.daheng-imaging.com/list-173-1.html",
    "https://www.daheng-imaging.com/product/",
    "https://www.daheng-imaging.com/index.php?m=content&c=index&a=lists&catid=33",
    "https://en.daheng-imaging.com/list-1-1.html",
    "https://en.daheng-imaging.com/index.php?m=content&c=index&a=lists&catid=2",
]

for u in urls:
    try:
        r = s.get(u, timeout=45)
    except Exception as e:
        print("ERR", u, e)
        continue
    t = r.text
    title = re.search(r"<title>(.*?)</title>", t, re.I | re.S)
    print("====", r.status_code, u, "len", len(t))
    print(" title", title.group(1).strip()[:80] if title else None)
    models = re.findall(
        r"(?:MER2?|ME2[PS]?|MARS|VENUS|HUARAY)[-A-Z0-9+_\(\)/]{4,40}",
        t,
        re.I,
    )
    uniq = list(dict.fromkeys(models))
    print(" models", len(uniq), uniq[:12])
    # table rows
    if "分辨率" in t or "Resolution" in t:
        print(" has resolution table")
    # save
    safe = re.sub(r"[^\w.-]+", "_", u)[:80]
    (OUT / f"page_{safe}.html").write_text(t[:500000], encoding="utf-8", errors="ignore")
    # look for ajax
    for m in re.findall(r"['\"]([^'\"]*(?:ajax|api|json|getlist)[^'\"]*)['\"]", t, re.I)[:15]:
        print(" ajax?", m[:120])
