"""Emit IO Industries clean outputs from CATALOG when adapter main cannot be run."""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.ioindustries.adapter import (  # noqa: E402
    CATALOG,
    RAW_DIR,
    catalog_to_rows,
    write_outputs,
)
import json
from datetime import date


def main() -> None:
    scraped_at = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(list(CATALOG), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = catalog_to_rows(scraped_at)
    write_outputs(rows)
    print(f"[done] {len(rows)} cameras", flush=True)


if __name__ == "__main__":
    main()
