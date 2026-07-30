"""Enrich existing hikrobot_cameras.json with VisionProductConfig details."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.hikrobot.adapter import (  # noqa: E402
    apply_detail,
    parse_detail,
    write_outputs,
)

CLEAN = _ROOT / "storage" / "clean"
CAM = CLEAN / "hikrobot_cameras.json"

# Keep area-scan families; drop line-scan / pure IR if desired
AREA_SERIES = {"CT", "CS", "CU", "CH", "CB", "CA", "CE", "CM", "XD", "MVGL", "工业面阵全系列"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sleep", type=float, default=0.2)
    ap.add_argument("--max", type=int, default=None)
    ap.add_argument("--filter-area", action="store_true", default=True)
    ap.add_argument("--keep-all-series", action="store_true")
    args = ap.parse_args()

    rows = json.loads(CAM.read_text(encoding="utf-8"))
    if args.filter_area and not args.keep_all_series:
        before = len(rows)
        rows = [
            r
            for r in rows
            if (r.get("series") or "") in AREA_SERIES
            or (r.get("series") or "").startswith("C")
            and r.get("series") not in ("CL", "CI")
        ]
        # stricter: exclude CL CI
        rows = [r for r in rows if r.get("series") not in ("CL", "CI")]
        print(f"[filter] area-ish {before} -> {len(rows)}")

    n = len(rows) if args.max is None else min(args.max, len(rows))
    print(f"[detail] {n} products")
    for i in range(n):
        r = rows[i]
        if r.get("status") == "list+detail" and r.get("lens_mount") and r.get("shutter"):
            continue
        pid = r.get("product_id")
        if not pid:
            continue
        try:
            detail = parse_detail(int(pid))
            apply_detail(r, detail)
        except Exception as e:
            r["status"] = f"detail_err:{type(e).__name__}"
        if (i + 1) % 30 == 0 or i + 1 == n:
            ok = sum(1 for x in rows[: i + 1] if x.get("lens_mount"))
            print(f"[detail] {i+1}/{n} lens_so_far={ok}", flush=True)
        time.sleep(args.sleep)

    # write full list back (not only filtered) if we filtered — reload merge
    if args.filter_area and not args.keep_all_series:
        all_rows = json.loads(CAM.read_text(encoding="utf-8"))
        by_id = {r.get("product_id"): r for r in rows}
        for r in all_rows:
            pid = r.get("product_id")
            if pid in by_id:
                r.update(by_id[pid])
        write_outputs(all_rows)
    else:
        write_outputs(rows)


if __name__ == "__main__":
    main()
