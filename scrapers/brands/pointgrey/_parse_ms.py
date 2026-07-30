import json
import re
from pathlib import Path

p = Path("scrapers/storage/raw/pointgrey_probe")
files = list(p.glob("b_*modelselector*"))
print("files", files)
for f in files:
    t = f.read_text(encoding="utf-8", errors="ignore")
    print(f.name, len(t))
    models = set(re.findall(r"BFS-[A-Z0-9\-]+", t))
    print("BFS", len(models))
    print(sorted(models)[:30])
    # try find embedded json arrays with Model
    for m in re.finditer(r"\{[^{}]{0,40}\"model\"[^{}]{20,400}\}", t, re.I):
        print("obj", m.group(0)[:300])
        break
    # script tags with large json
    for m in re.finditer(r"<script[^>]*>(.*?)</script>", t, re.I | re.S):
        body = m.group(1)
        if "BFS-" in body and len(body) > 5000:
            print("script len", len(body), "bfs", body.count("BFS-"))
            # try extract JSON array
            for pat in [
                r"(\[\s*\{[^\]]{1000,}\]\s*)",
            ]:
                pass
            idx = body.find("BFS-")
            print(body[max(0, idx - 100) : idx + 300][:400])
            break
