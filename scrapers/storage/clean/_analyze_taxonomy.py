# -*- coding: utf-8 -*-
"""Analyze camera JSON files for taxonomy classification report."""
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path(r"C:\Users\22082\camera-selector\scrapers\storage\clean")

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        # sometimes wrapped
        for k in ("items", "cameras", "data", "products"):
            if k in data and isinstance(data[k], list):
                return data[k]
        return [data]
    return data if isinstance(data, list) else []

def top_n(counter, n=12):
    return counter.most_common(n)

def analyze_file(path):
    items = load_json(path)
    cats = Counter()
    fams = Counter()
    series = Counter()
    for it in items:
        if not isinstance(it, dict):
            continue
        c = it.get("category")
        f = it.get("family")
        s = it.get("series")
        if c is not None and str(c).strip():
            cats[str(c).strip()] += 1
        else:
            cats["(null/empty)"] += 1
        if f is not None and str(f).strip():
            fams[str(f).strip()] += 1
        else:
            fams["(null/empty)"] += 1
        if s is not None and str(s).strip():
            series[str(s).strip()] += 1
        else:
            series["(null/empty)"] += 1
    return {
        "count": len(items),
        "categories": cats,
        "families": fams,
        "series": series,
        "items": items,
    }

def main():
    area_files = sorted(DIR.glob("*_cameras.json"))
    # exclude linescan from area
    area_files = [p for p in area_files if "linescan" not in p.name]
    linescan_files = sorted(DIR.glob("*_linescan_cameras.json"))
    sensor_files = sorted(DIR.glob("*_sensors.json")) + sorted(DIR.glob("*_linescan_sensors.json"))
    # also sensor_library
    sensor_lib = DIR / "sensor_library.json"

    print("=" * 80)
    print("AREA SCAN CAMERAS (*_cameras.json, excluding linescan)")
    print("=" * 80)

    area_results = {}
    for p in area_files:
        slug = p.name.replace("_cameras.json", "")
        r = analyze_file(p)
        area_results[slug] = r
        print(f"\n### {slug}  models={r['count']}")
        print(f"  category top: {top_n(r['categories'], 15)}")
        print(f"  family top:   {top_n(r['families'], 12)}")
        print(f"  series top:   {top_n(r['series'], 12)}")

    print("\n" + "=" * 80)
    print("LINESCAN CAMERAS (*_linescan_cameras.json)")
    print("=" * 80)

    linescan_results = {}
    for p in linescan_files:
        slug = p.name.replace("_linescan_cameras.json", "")
        r = analyze_file(p)
        linescan_results[slug] = r
        print(f"\n### {slug} (linescan)  models={r['count']}")
        print(f"  category top: {top_n(r['categories'], 15)}")
        print(f"  family top:   {top_n(r['families'], 12)}")
        print(f"  series top:   {top_n(r['series'], 12)}")

    print("\n" + "=" * 80)
    print("SENSOR FILES")
    print("=" * 80)
    sensor_results = {}
    for p in sensor_files:
        if p.name == "sensor_library.json":
            continue
        slug = p.name.replace(".json", "")
        r = analyze_file(p)
        sensor_results[slug] = r
        print(f"\n### {slug}  models={r['count']}")
        print(f"  category top: {top_n(r['categories'], 10)}")
        print(f"  family top:   {top_n(r['families'], 8)}")
        print(f"  series top:   {top_n(r['series'], 8)}")

    if sensor_lib.exists():
        r = analyze_file(sensor_lib)
        print(f"\n### sensor_library  models={r['count']}")
        print(f"  category top: {top_n(r['categories'], 10)}")
        print(f"  family top:   {top_n(r['families'], 8)}")
        print(f"  series top:   {top_n(r['series'], 8)}")

    # Focus brands category scan
    focus = [
        "revealer", "sszn", "andor", "pco", "photometrics", "princeton",
        "tucsen", "mikrotron", "optronis", "bopixel", "hikrobot", "basler",
    ]
    print("\n" + "=" * 80)
    print("FOCUS BRANDS - DETAILED CATEGORY/FAMILY/SERIES")
    print("=" * 80)
    for slug in focus:
        for kind, results in [("area", area_results), ("linescan", linescan_results)]:
            if slug in results:
                r = results[slug]
                print(f"\n>>> {slug} [{kind}] n={r['count']}")
                print("  ALL categories:", dict(r["categories"]))
                print("  ALL families:", dict(r["families"]))
                print("  series top20:", top_n(r["series"], 20))
                # sample product_name / category combos for mixed brands
                if slug in ("sszn", "revealer", "tucsen", "pco", "andor"):
                    combos = Counter()
                    for it in r["items"]:
                        key = (
                            str(it.get("category") or ""),
                            str(it.get("family") or ""),
                            str(it.get("series") or ""),
                        )
                        combos[key] += 1
                    print("  cat|fam|series combos:")
                    for k, v in combos.most_common(30):
                        print(f"    {v:4d}  cat={k[0]!r} fam={k[1]!r} ser={k[2]!r}")

    # FPS distribution for high-speed candidates
    print("\n" + "=" * 80)
    print("FPS STATS (selected brands)")
    print("=" * 80)
    for slug in ["sszn", "revealer", "mikrotron", "optronis", "ximea", "emergent", "adimec", "photonfocus"]:
        if slug not in area_results:
            continue
        items = area_results[slug]["items"]
        fps_vals = []
        for it in items:
            f = it.get("fps") or it.get("max_fps")
            if f is not None:
                try:
                    fps_vals.append(float(f))
                except (TypeError, ValueError):
                    pass
        if fps_vals:
            fps_vals.sort(reverse=True)
            over1k = sum(1 for x in fps_vals if x >= 1000)
            over10k = sum(1 for x in fps_vals if x >= 10000)
            print(f"  {slug}: n={len(items)} fps_n={len(fps_vals)} max={max(fps_vals)} "
                  f"median={fps_vals[len(fps_vals)//2]} >=1k={over1k} >=10k={over10k}")
            # category vs high fps
            by_cat_high = Counter()
            for it in items:
                f = it.get("fps") or it.get("max_fps")
                try:
                    fv = float(f) if f is not None else 0
                except (TypeError, ValueError):
                    fv = 0
                if fv >= 1000:
                    by_cat_high[str(it.get("category") or it.get("family") or it.get("series") or "?")] += 1
            if by_cat_high:
                print(f"    high-fps categories: {dict(by_cat_high)}")

    # Summary totals
    print("\n" + "=" * 80)
    print("SUMMARY COUNTS")
    print("=" * 80)
    print("Area brands:", len(area_results), "total models:", sum(r["count"] for r in area_results.values()))
    print("Linescan brands:", len(linescan_results), "total models:", sum(r["count"] for r in linescan_results.values()))
    print("\nArea brand list:")
    for slug, r in sorted(area_results.items(), key=lambda x: -x[1]["count"]):
        print(f"  {slug:20s} {r['count']:5d}")
    print("\nLinescan brand list:")
    for slug, r in sorted(linescan_results.items(), key=lambda x: -x[1]["count"]):
        print(f"  {slug:20s} {r['count']:5d}")

    # Global category values across all area
    all_cats = Counter()
    all_fams = Counter()
    for slug, r in area_results.items():
        for k, v in r["categories"].items():
            all_cats[f"{slug}:{k}"] += v
        # also raw category global
    global_cat = Counter()
    global_fam = Counter()
    for slug, r in area_results.items():
        for k, v in r["categories"].items():
            global_cat[k] += v
        for k, v in r["families"].items():
            global_fam[k] += v
    print("\nGLOBAL area categories:")
    for k, v in global_cat.most_common(50):
        print(f"  {v:5d}  {k}")
    print("\nGLOBAL area families:")
    for k, v in global_fam.most_common(40):
        print(f"  {v:5d}  {k}")

    # save machine-readable summary
    out = {
        "area": {s: {"count": r["count"], "categories": dict(r["categories"]),
                     "families": dict(r["families"]), "series_top": top_n(r["series"], 15)}
                 for s, r in area_results.items()},
        "linescan": {s: {"count": r["count"], "categories": dict(r["categories"]),
                         "families": dict(r["families"]), "series_top": top_n(r["series"], 15)}
                     for s, r in linescan_results.items()},
    }
    out_path = DIR / "_taxonomy_analysis.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\nWrote {out_path}")

if __name__ == "__main__":
    main()
