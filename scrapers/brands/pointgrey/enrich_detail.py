"""
Enrich pointgrey_cameras.json with sensor / resolution / shutter / optical from product pages.

Usage:
  python -m scrapers.brands.pointgrey.enrich_detail
  python -m scrapers.brands.pointgrey.enrich_detail --max 20
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))

from scrapers.brands.pointgrey.adapter import write_outputs  # noqa: E402
from scrapers.lib.normalize import parse_resolution_hv  # noqa: E402
from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

CLEAN = _ROOT / "storage" / "clean"
CAM = CLEAN / "pointgrey_cameras.json"
RAW = _ROOT / "storage" / "raw" / "pointgrey" / "details"
RAW.mkdir(parents=True, exist_ok=True)

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def parse_specs_html(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    pairs: dict[str, str] = {}
    for dt in soup.find_all(["dt", "th"]):
        label = dt.get_text(" ", strip=True)
        dd = dt.find_next_sibling(["dd", "td"])
        if not dd:
            continue
        val = dd.get_text(" ", strip=True)
        if label and val:
            pairs[label] = val
    # fallback regex
    if "Sensor Model" not in pairs:
        for label in [
            "Sensor Model",
            "Resolution",
            "Shutter type",
            "Sensor Format",
            "Pixel Size",
            "Max Frame Rate Standard",
            "Megapixels",
        ]:
            m = re.search(
                re.escape(label) + r"</dt>\s*<dd[^>]*>(.*?)</dd>",
                html,
                re.I | re.S,
            )
            if m:
                pairs[label] = re.sub(r"<[^>]+>", "", m.group(1)).strip()
    return pairs


def apply_specs(row: dict[str, Any], specs: dict[str, str]) -> None:
    if not specs:
        return
    sensor = specs.get("Sensor Model") or specs.get("Sensor")
    if sensor:
        sensor = sensor.strip()
        m = re.match(
            r"^(Sony|onsemi|OnSemi|Gpixel|ams|Teledyne|e2v)\s+(.+)$",
            sensor,
            re.I,
        )
        if m:
            row["chip_vendor_guess"] = m.group(1)
            row["sensor"] = m.group(2).strip()
        else:
            row["sensor"] = sensor
            row["chip_vendor_guess"] = guess_sensor_vendor(sensor)

    res = specs.get("Resolution")
    if res:
        w, h, t = parse_resolution_hv(res.replace("×", "x"))
        if w:
            row["res_w"], row["res_h"], row["res_text"] = w, h, t
            row["mp"] = round(w * h / 1e6, 2)

    pix = specs.get("Pixel Size")
    if pix:
        try:
            row["pixel_um"] = float(re.search(r"[\d.]+", pix).group(0))
        except Exception:
            pass

    fmt = specs.get("Sensor Format")
    if fmt:
        row["optical_format"] = fmt.replace("”", '"').replace("″", '"')

    shut = specs.get("Shutter type") or specs.get("Shutter Type")
    if shut:
        low = shut.lower()
        if "global" in low and "rolling" in low:
            row["shutter"] = "Global & Rolling"
        elif "global" in low:
            row["shutter"] = "Global"
        elif "rolling" in low:
            row["shutter"] = "Rolling"

    fps = specs.get("Max Frame Rate Standard")
    if fps:
        try:
            row["fps"] = float(re.search(r"[\d.]+", fps).group(0))
        except Exception:
            pass

    row["status"] = "model_finder+detail"
    row["source"] = "teledynevisionsolutions.com/modelselector+product"


def fetch_specs(url: str, model: str) -> dict[str, str]:
    if not url:
        return {}
    # ensure model query present
    if "model=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}model={model}"
    r = SESSION.get(url, timeout=60)
    if r.status_code != 200:
        return {}
    safe = re.sub(r"[^\w.\-]+", "_", model)[:80]
    (RAW / f"{safe}.html").write_text(r.text, encoding="utf-8", errors="ignore")
    return parse_specs_html(r.text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=None)
    ap.add_argument("--sleep", type=float, default=0.35)
    ap.add_argument("--only-missing", action="store_true", default=True)
    args = ap.parse_args()

    rows = json.loads(CAM.read_text(encoding="utf-8"))
    n = len(rows) if args.max is None else min(args.max, len(rows))
    print(f"[enrich] {n}/{len(rows)} products", flush=True)

    ok = 0
    fail = 0
    for i in range(n):
        r = rows[i]
        if args.only_missing and r.get("sensor") and r.get("res_w"):
            continue
        model = r.get("model") or ""
        url = r.get("url") or ""
        try:
            specs = fetch_specs(url, model)
            if specs.get("Sensor Model") or specs.get("Resolution"):
                apply_specs(r, specs)
                ok += 1
            else:
                fail += 1
                r["status"] = "detail_no_specs"
        except Exception as e:
            fail += 1
            r["status"] = f"detail_err:{type(e).__name__}"
        if (i + 1) % 20 == 0 or i + 1 == n:
            print(
                f"[{i+1}/{n}] ok={ok} fail={fail} "
                f"sensor={sum(1 for x in rows if x.get('sensor'))} "
                f"res={sum(1 for x in rows if x.get('res_w'))}",
                flush=True,
            )
        time.sleep(args.sleep)

    write_outputs(rows)
    print(
        f"[done] sensor={sum(1 for r in rows if r.get('sensor'))}/{len(rows)} "
        f"res={sum(1 for r in rows if r.get('res_w'))}/{len(rows)} "
        f"shutter={sum(1 for r in rows if r.get('shutter'))}/{len(rows)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
