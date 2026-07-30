import json
from pathlib import Path

rows = json.loads(
    Path("scrapers/storage/clean/chromasens_linescan_cameras.json").read_text(encoding="utf-8")
)
print("n", len(rows))
for r in rows:
    print(
        f"{r['model'][:48]:48} res={str(r.get('res_text')):12} "
        f"kHz={r.get('line_rate_khz')} iface={r.get('interface')} ser={r.get('series')}"
    )
print("missing res", [r["model"] for r in rows if not r.get("res_w")])
