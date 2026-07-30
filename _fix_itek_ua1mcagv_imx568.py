"""Apply user-confirmed sensor for UA1MCAGV-113M: Sony IMX568."""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
PATH = CLEAN / "itek_cameras.json"
CURATED = Path(__file__).resolve().parent / "scrapers" / "storage" / "curated_sensors.json"
MODEL = "UA1MCAGV-113M"


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    curated = json.loads(CURATED.read_text(encoding="utf-8")) if CURATED.exists() else {}
    found = False
    for r in rows:
        if (r.get("model") or "").strip() != MODEL:
            continue
        old = r.get("sensor")
        r["sensor"] = "IMX568"
        r["sensor_manufacturer"] = "Sony"
        r["chip_vendor_guess"] = "Sony"
        r["sensor_confidence"] = "high"
        r["sensor_source"] = (
            "user confirm: Sony IMX568; res 1272x798; "
            "confidence sensor**** pixel***** res***** BOM***"
        )
        prev = r.get("remark") or ""
        tag = f"sensor_fill: {old!r} -> IMX568; user-confirmed Sony IMX568"
        if "IMX568" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        curated.setdefault("itek", {})[MODEL] = {
            "sensor": "IMX568",
            "chip_vendor": "Sony",
            "source": "user confirm table UA1MCAGV-113M Sony IMX568 1272x798",
            "confidence": "high",
        }
        found = True
        print(
            f"updated {MODEL}: {old!r} -> IMX568 | px={r.get('pixel_um')} "
            f"| {r.get('res_w')}x{r.get('res_h')}"
        )
        break
    if not found:
        raise SystemExit("model not found")

    PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with PATH.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    CURATED.write_text(json.dumps(curated, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ok")


if __name__ == "__main__":
    main()
