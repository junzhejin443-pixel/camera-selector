"""Map residual linescan line rates from fps/model encoding (ToupTek/Luster/Princeton)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"

PATCHES: dict[str, dict[str, dict]] = {
    "touptek_cameras.json": {
        "SWIR2048L3A-CL80K": {
            "line_rate_khz": 79.0,
            "line_rate_text": "79 kHz @ 2048x1",
            "scan_type": "line-scan",
            "note": "from fps_text 79K; model CL80K class",
        },
        "SWIR2048L3B-CL80K": {
            "line_rate_khz": 79.0,
            "line_rate_text": "79 kHz @ 2048x1",
            "scan_type": "line-scan",
            "note": "from fps_text 79K; model CL80K class",
        },
        "sCCD01AM": {
            "line_rate_khz": 0.012,
            "line_rate_text": "12 Hz (0.012 kHz) spectra/line rate",
            "scan_type": "line-scan",
            "note": "scientific linear CCD 12 spectra/s; not industrial kHz class",
        },
    },
    "luster_cameras.json": {
        "CB1000-GE1K-15S": {
            "line_rate_khz": 15.0,
            "line_rate_text": "15 kHz",
            "scan_type": "line-scan",
            "note": "model -15S + scraped fps=15 as line rate kHz",
        },
        "CB1000-GE1K-80S": {
            "line_rate_khz": 70.0,
            "line_rate_text": "70 kHz (scraped; model -80S class)",
            "scan_type": "line-scan",
            "note": "scraped fps=70 as line rate; model name 80S may be class",
        },
        "CB1000-GE2K-40S": {
            "line_rate_khz": 40.0,
            "line_rate_text": "40 kHz (model -40S)",
            "scan_type": "line-scan",
            "note": "model CB1000-GE2K-40S encodes 40 kHz; scraped fps=25 may be partial mode",
        },
    },
    "princeton_cameras.json": {
        "PYR-1024-17": {
            "line_rate_khz": 0.1,
            "line_rate_text": "100 Hz spectra/s class (~0.1 kHz)",
            "note": "PyLoN IR scientific linear; 100 spectra/s class est from fps_est",
        },
        "PYR-1024-22": {
            "line_rate_khz": 0.1,
            "line_rate_text": "100 Hz spectra/s class (~0.1 kHz)",
            "note": "PyLoN IR scientific linear; 100 spectra/s class est from fps_est",
        },
    },
}


def main() -> None:
    total = 0
    for fname, mmap in PATCHES.items():
        path = CLEAN / fname
        rows = json.loads(path.read_text(encoding="utf-8"))
        n = 0
        for r in rows:
            p = dict(mmap.get(r.get("model") or "") or {})
            if not p:
                continue
            note = p.pop("note", None)
            old = r.get("line_rate_khz")
            for k, v in p.items():
                r[k] = v
            if note:
                prev = r.get("remark") or ""
                if "line_rate_fill" not in prev:
                    r["remark"] = (
                        f"{prev} | line_rate_fill: {old} -> {r.get('line_rate_khz')}; {note}"
                    ).strip(" |")
            n += 1
            print(f"  {r.get('model')}: {old} -> {r.get('line_rate_khz')}")
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        fields: list[str] = []
        for r in rows:
            for k in r:
                if k not in fields:
                    fields.append(k)
        with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        print(f"[done] {fname} filled={n}")
        total += n
    print(f"TOTAL={total}")


if __name__ == "__main__":
    main()
