import json
from pathlib import Path
from collections import Counter

rows = json.loads(
    Path("scrapers/storage/clean/hikrobot_linescan_cameras.json").read_text(encoding="utf-8")
)
dalsa = [c for c in rows if "DALSA" in str(c.get("sensor") or "").upper()]
print("count", len(dalsa))
print()
g = Counter()
for c in dalsa:
    g[
        (
            c.get("res_w"),
            c.get("res_h"),
            c.get("pixel_um"),
            c.get("color"),
            c.get("interface"),
        )
    ] += 1
print("by res / pixel / color / interface:")
for k, v in sorted(g.items(), key=lambda x: (-x[1], str(x[0]))):
    print(f"  {v:2d}  res={k[0]}x{k[1]}  px={k[2]}  color={k[3]}  if={k[4]}")
print()
print(
    f"{'model':28s} {'res':12s} {'px':6s} {'color':8s} {'iface':14s} {'rate':8s} name"
)
print("-" * 110)
for c in sorted(dalsa, key=lambda x: (x.get("res_w") or 0, x.get("model") or "")):
    res = f"{c.get('res_w')}x{c.get('res_h')}"
    rate = c.get("line_rate_khz") or c.get("fps") or ""
    name = (c.get("product_name") or c.get("series") or "")[:36]
    print(
        f"{c.get('model') or '':28s} {res:12s} {str(c.get('pixel_um') or ''):6s} "
        f"{str(c.get('color') or ''):8s} {str(c.get('interface') or ''):14s} "
        f"{str(rate):8s} {name}"
    )
