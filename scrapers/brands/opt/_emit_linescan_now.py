"""Emit OPT CL1 linescan clean files (no network). Run: python scrapers/brands/opt/_emit_linescan_now.py"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.opt.adapter_linescan import curated_rows, dedupe, write_outputs  # noqa: E402

if __name__ == "__main__":
    rows = dedupe(curated_rows())
    write_outputs(rows)
    print("EMIT_OK", len(rows))
