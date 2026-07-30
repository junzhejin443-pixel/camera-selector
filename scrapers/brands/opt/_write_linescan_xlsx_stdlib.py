"""Write OPT linescan xlsx from clean JSON using stdlib only (zipfile + xml)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.opt.adapter_linescan import write_xlsx_stdlib  # noqa: E402

JPATH = _ROOT / "storage" / "clean" / "opt_linescan_cameras.json"
OUT_CLEAN = _ROOT / "storage" / "clean" / "opt_linescan_cameras.xlsx"
OUT_DESK = Path(r"C:\Users\22082\Desktop\OPT_线阵相机列表.xlsx")


def main() -> None:
    rows = json.loads(JPATH.read_text(encoding="utf-8"))
    write_xlsx_stdlib(OUT_CLEAN, rows)
    try:
        write_xlsx_stdlib(OUT_DESK, rows)
    except Exception as e:
        print("[warn] desktop", e)
    print("XLSX_OK", len(rows))


if __name__ == "__main__":
    main()
