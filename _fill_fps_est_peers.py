"""Fill fps_est (peer analogy) only when real fps is missing.

Rules (user):
  - Only when no real collected/official fps
  - Must be traceable (source models/brands)
  - NOT real acquisition — UI must not show as fps
  - Prefer same chip + same interface class across brands

Writes:
  fps_est          float
  fps_est_method   "peer_chip_iface"
  fps_est_source   short provenance string
  fps_est_peers_n  int
  remark           append note
Does NOT write fps.
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLEAN = ROOT / "scrapers" / "storage" / "clean"
MASTER = CLEAN / "ALL_cameras_list.json"

# brands preferred when picking peers (OEM / industrial mainstream)
PREF_BRAND_SUBSTR = (
    "大华",
    "华睿",
    "海康",
    "Basler",
    "AVT",
    "迈德",
    "Dahua",
    "Hik",
    "JAI",
    "Lucid",
    "IDS",
    "Baumer",
)


def empty_fps(v) -> bool:
    if v is None or v == "":
        return True
    try:
        return float(v) == 0
    except (TypeError, ValueError):
        return True


def chip_key(s: str | None) -> str:
    if not s:
        return ""
    u = str(s).upper().replace(" ", "")
    m = re.search(
        r"(IMX\d+|PYTHON\d+|XGS\d+|AR0\d+|GMAX\d+|GSPRINT\d+|GLT?\d+|CMV\d+|MT9[\w-]+|"
        r"EV76C\d+|KAI-?[\w-]+)",
        u,
    )
    return m.group(1) if m else ""


def iface_class(iface: str | None) -> str:
    s = (iface or "").upper().replace(" ", "").replace("_", "")
    if "10GIG" in s or "10GE" in s:
        return "10GigE"
    if "5GIG" in s:
        return "5GigE"
    if "25GIG" in s:
        return "25GigE"
    if "2.5GIG" in s:
        return "2.5GigE"
    if "2GIG" in s or "DUALGIG" in s:
        return "2GigE"
    if "GIGE" in s or "GIGABIT" in s:
        return "GigE"
    if "USB3" in s:
        return "USB3"
    if "USB2" in s:
        return "USB2"
    if "CXP12" in s:
        return "CXP12"
    if "CXP6" in s or "CXP" in s:
        return "CXP"
    if "FPD" in s:
        return "FPD-Link"
    if "GMSL" in s:
        return "GMSL2"
    if "CSI" in s or "MIPI" in s:
        return "CSI-2"
    if "CLHS" in s:
        return "CLHS"
    if re.search(r"\bCL\b|CAMERALINK", s):
        return "CL"
    return (iface or "other").strip() or "other"


def is_pref_brand(brand: str | None) -> bool:
    b = brand or ""
    return any(x in b for x in PREF_BRAND_SUBSTR)


def build_peer_index(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    idx: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        if empty_fps(r.get("fps")):
            continue
        # do not use other estimates as peers
        if r.get("fps_est_method") or r.get("data_source_fps") in {
            "peer_chip_iface",
            "alvium_csi2_sibling",
            "estimated",
        }:
            # if fps was real but also has est flag on another field — still ok if fps is real
            if r.get("data_flag_fps") in {"estimated", "peer_estimate", "sibling_estimate"}:
                continue
        ck = chip_key(r.get("sensor"))
        if not ck:
            continue
        ic = iface_class(r.get("interface"))
        try:
            fps = float(r["fps"])
        except (TypeError, ValueError):
            continue
        if fps <= 0 or fps > 10000:
            continue
        idx[(ck, ic)].append(
            {
                "fps": fps,
                "brand": r.get("brand") or r.get("brand_key"),
                "model": r.get("model"),
                "brand_key": r.get("brand_key"),
            }
        )
    return idx


def pick_estimate(
    peers: list[dict],
) -> tuple[float | None, str, int]:
    if not peers:
        return None, "", 0
    pref = [p for p in peers if is_pref_brand(p.get("brand"))]
    use = pref if len(pref) >= 2 else peers
    fps_list = sorted(p["fps"] for p in use)
    med = float(statistics.median(fps_list))
    # round sensibly
    if med >= 100:
        med_r = round(med, 0)
    elif med >= 10:
        med_r = round(med, 1)
    else:
        med_r = round(med, 2)
    # provenance: up to 5 sample models near median
    use_sorted = sorted(use, key=lambda p: abs(p["fps"] - med))
    samples = []
    seen = set()
    for p in use_sorted:
        key = f"{p.get('brand')}:{p.get('model')}"
        if key in seen:
            continue
        seen.add(key)
        samples.append(f"{p.get('brand')}/{p.get('model')}={p['fps']}")
        if len(samples) >= 5:
            break
    src = (
        f"median={med_r} n={len(use)} chip+iface peers; e.g. "
        + "; ".join(samples)
    )
    return med_r, src, len(use)


def fill_brand_file(path: Path, peer_idx: dict, brand_keys: set[str] | None = None) -> int:
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        if brand_keys is not None:
            # file is brand-specific; skip filter
            pass
        if not empty_fps(r.get("fps")):
            # has real fps — clear any stale est display confusion, keep est optional
            continue
        ck = chip_key(r.get("sensor"))
        ic = iface_class(r.get("interface"))
        if not ck:
            continue
        peers = peer_idx.get((ck, ic)) or []
        # exclude same brand_key peers if present
        bk = path.stem.replace("_cameras", "").replace("_linescan_cameras", "")
        peers = [p for p in peers if (p.get("brand_key") or "") != bk]
        est, src, pn = pick_estimate(peers)
        if est is None:
            continue
        r["fps_est"] = est
        r["fps_est_method"] = "peer_chip_iface"
        r["fps_est_source"] = src[:500]
        r["fps_est_peers_n"] = pn
        # explicit: not real acquisition
        r["data_flag_fps"] = "estimated_peer_not_measured"
        prev = r.get("remark") or ""
        tag = "fps_est_peer"
        if tag not in prev:
            r["remark"] = (
                f"{prev} | {tag}: ~{est}fps from {pn} peers same chip+iface "
                f"(NOT measured; UI hidden)"
            ).strip(" |")
        n += 1
        print(f"  {r.get('model')}: fps_est={est}  ({pn} peers)  {ck}+{ic}")
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    # csv
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return n


def demote_avt_sibling_estimates() -> int:
    """Move Alvium FP3/GM2 sibling 'fps' into fps_est; clear fps for UI."""
    path = CLEAN / "avt_cameras.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        src = r.get("data_source_fps") or ""
        remark = r.get("remark") or ""
        if src != "alvium_csi2_sibling" and "fps≈" not in remark and "csi2_sibling" not in remark:
            if "from Alvium" not in remark and "same Alvium suffix" not in remark:
                continue
        if empty_fps(r.get("fps")):
            continue
        # demote
        r["fps_est"] = float(r["fps"])
        r["fps_est_method"] = "alvium_csi2_sibling"
        r["fps_est_source"] = remark[:500] if remark else "Alvium CSI-2 same-suffix sibling"
        r["data_flag_fps"] = "estimated_sibling_not_measured"
        r["data_source_fps"] = "alvium_csi2_sibling"
        r["fps"] = None
        n += 1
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
    print(f"[avt] demoted sibling fps -> fps_est: {n}")
    return n


def main() -> None:
    master = json.loads(MASTER.read_text(encoding="utf-8"))
    # Build peer index from master, but treat estimated flags as non-peers
    # First: demote AVT so they don't pollute peers and UI
    demote_avt_sibling_estimates()
    # reload avt into a combined list for peers: use clean brand files with real fps
    peer_rows: list[dict] = []
    for p in sorted(CLEAN.glob("*_cameras.json")):
        if p.name.startswith("ALL_"):
            continue
        if "linescan" in p.name:
            continue
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        bk = p.name.replace("_cameras.json", "")
        for r in rows:
            r = dict(r)
            r["brand_key"] = r.get("brand_key") or bk
            # skip estimated fps values for peer building
            if r.get("data_flag_fps") in {
                "estimated_peer_not_measured",
                "estimated_sibling_not_measured",
                "estimated",
                "peer_estimate",
            }:
                continue
            if empty_fps(r.get("fps")):
                continue
            peer_rows.append(r)

    peer_idx = build_peer_index(peer_rows)
    print(f"[peers] index keys={len(peer_idx)} samples from {len(peer_rows)} rows")

    n = fill_brand_file(CLEAN / "inovance_cameras.json", peer_idx)
    print(f"[inovance] filled fps_est for {n} models (fps field untouched if empty)")


if __name__ == "__main__":
    main()
