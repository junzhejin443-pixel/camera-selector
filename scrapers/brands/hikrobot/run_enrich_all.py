import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent))

from scrapers.brands.hikrobot.adapter import apply_detail, parse_detail, write_outputs

CAM = ROOT / "storage" / "clean" / "hikrobot_cameras.json"


def main() -> None:
    rows = json.loads(CAM.read_text(encoding="utf-8"))
    print("rows", len(rows), flush=True)
    for i, r in enumerate(rows):
        pid = r.get("product_id")
        if not pid:
            continue
        try:
            apply_detail(r, parse_detail(int(pid)))
        except Exception as e:
            r["status"] = f"detail_err:{type(e).__name__}"
        if (i + 1) % 40 == 0 or i + 1 == len(rows):
            lens = sum(1 for x in rows if x.get("lens_mount"))
            shut = sum(1 for x in rows if x.get("shutter"))
            print(f"{i+1}/{len(rows)} lens={lens} shutter={shut}", flush=True)
        time.sleep(0.18)
    write_outputs(rows)
    print("done", flush=True)


if __name__ == "__main__":
    main()
