"""Offline emit Emergent line-scan outputs from CATALOG (no network).

Usage:
  python -m scrapers.brands.emergent._emit_linescan_from_catalog
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.emergent.adapter_linescan import (  # noqa: E402
    CATALOG,
    RAW_DIR,
    catalog_to_rows,
    write_outputs,
)
import json  # noqa: E402


def main() -> None:
    scraped_at = "2026-07-19"
    if scraped_at != date.today().isoformat():
        # keep explicit date from task; still valid if run later
        pass
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    collected = list(CATALOG)
    (RAW_DIR / "linescan_all_products.json").write_text(
        json.dumps(collected, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = catalog_to_rows(scraped_at, collected)
    write_outputs(rows)
    print(f"[done] {len(rows)} emergent linescan from CATALOG", flush=True)


if __name__ == "__main__":
    main()
