"""Write openpyxl xlsx from existing clean JSON (no network)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.ioindustries.adapter import write_xlsx  # noqa: E402

JPATH = _ROOT / "storage" / "clean" / "ioindustries_cameras.json"


def main() -> None:
    rows = json.loads(JPATH.read_text(encoding="utf-8"))
    write_xlsx(rows)
    print(f"[done] xlsx for {len(rows)} rows", flush=True)


if __name__ == "__main__":
    main()
