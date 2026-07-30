"""Rebuild all Phantom clean outputs from CATALOG (no network).

Usage (from camera-selector repo root):
  python -m scrapers.brands.phantom._rebuild_clean
  python -m scrapers.brands.phantom.adapter --from-cache
"""
from __future__ import annotations

import json

from scrapers.brands.phantom.adapter import (
    CATALOG,
    RAW_DIR,
    catalog_to_rows,
    write_outputs,
)


def main() -> None:
    scraped_at = "2026-07-19"
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "all_products.json").write_text(
        json.dumps(CATALOG, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = catalog_to_rows(scraped_at)
    write_outputs(rows)
    print(f"[done] {len(rows)} cameras (catalog={len(CATALOG)})")


if __name__ == "__main__":
    main()
