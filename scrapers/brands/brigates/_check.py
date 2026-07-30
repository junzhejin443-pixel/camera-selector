import json
from pathlib import Path

for name in ["brigates_linescan_cameras", "brigates_linescan_sensors"]:
    rows = json.loads(
        (Path("scrapers/storage/clean") / f"{name}.json").read_text(encoding="utf-8")
    )
    print("\n====", name, len(rows))
    for r in rows:
        print(
            f"{r['model']:28} kind={r.get('product_kind'):7} "
            f"res={str(r.get('res_text')):14} kHz={str(r.get('line_rate_khz')):8} "
            f"px={r.get('pixel_um')} iface={r.get('interface')}"
        )
