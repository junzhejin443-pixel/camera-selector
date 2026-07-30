import json
from pathlib import Path

rows = json.loads(
    Path("scrapers/storage/clean/gpixel_linescan_cameras.json").read_text(encoding="utf-8")
)
print("n=", len(rows))
for r in rows:
    print(
        f"{r['model']:16} series={r.get('series'):4} type={r.get('scan_type'):10} "
        f"res={str(r.get('res_text')):14} kHz={str(r.get('line_rate_khz')):8} "
        f"px={r.get('pixel_um')} iface={r.get('interface')} tdi={r.get('tdi_stages')}"
    )
print("missing res", [r["model"] for r in rows if not r.get("res_w")])
print("missing rate", [r["model"] for r in rows if r.get("line_rate_khz") is None])
