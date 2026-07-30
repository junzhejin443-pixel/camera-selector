from pathlib import Path
import json
from collections import Counter
from scrapers.brands.andor.adapter import parse_product_page, write_outputs

raw = Path(__file__).resolve().parents[2] / "storage" / "raw" / "andor"
rows = []
for p in sorted(raw.glob("detail_*.html")):
    slug = p.name.replace("detail_", "").replace(".html", "")
    if "ixon" in slug:
        url = f"https://andor.oxinst.com/products/ixon-emccd-camera-series/{slug}"
    elif "istar" in slug:
        url = f"https://andor.oxinst.com/products/intensified-camera-series/{slug}"
    else:
        url = f"https://andor.oxinst.com/products/scmos-camera-series/{slug}"
    part = parse_product_page(p.read_text(encoding="utf-8", errors="replace"), url, slug)
    rows.extend(part)
    for x in part:
        print(
            f"{slug:22s} {x['model']!r:32s} res={x.get('res_text')} mp={x.get('mp')} fps={x.get('fps')}"
        )

write_outputs(rows)
clean = json.loads(
    (Path(__file__).resolve().parents[2] / "storage/clean/andor_cameras.json").read_text(
        encoding="utf-8"
    )
)
print(
    "n",
    len(clean),
    "res",
    sum(1 for r in clean if r.get("res_w")),
    "fps",
    sum(1 for r in clean if r.get("fps")),
    Counter(r["series"] for r in clean),
)
