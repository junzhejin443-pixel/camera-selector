"""Quick quality check of hamamatsu linescan clean JSON."""
import json
from pathlib import Path

rows = json.loads(
    Path("scrapers/storage/clean/hamamatsu_linescan_cameras.json").read_text(encoding="utf-8")
)
print("n=", len(rows))
for r in rows:
    print(
        f"{r['model']:16} res={str(r.get('res_text')):12} "
        f"kHz={str(r.get('line_rate_khz')):8} px={r.get('pixel_um')} "
        f"iface={r.get('interface')} type={r.get('scan_type')}"
    )
print("missing res:", [r["model"] for r in rows if not r.get("res_w")])
print("missing rate:", [r["model"] for r in rows if r.get("line_rate_khz") is None])

blocks = json.loads(
    Path("scrapers/storage/raw/hamamatsu/all_spec_blocks.json").read_text(encoding="utf-8")
)
print("\n--- C14300 block keys sample ---")
for b in blocks:
    if "C14300" in (b.get("Type number") or ""):
        print(b.get("Type number"), list(b.keys())[:15])
        break
