"""Parse Basler camera model names for mono/color (and related hints)."""
from __future__ import annotations

import re


def _strip_model(model: str) -> str:
    s = model.strip()
    s = re.sub(r"\s*-\s*Tray\s*\([^)]*\)\s*", "", s, flags=re.I)
    s = re.sub(
        r"\s*\((?:No-Mount|CS-Mount|S-Mount|C-Mount|F-Mount|M\d+-Mount)\)\s*",
        "",
        s,
        flags=re.I,
    )
    # trailing spectrum / line tags (may repeat)
    s = re.sub(r"(?:BAS|PRO|IP67|SWIR|UV|NIR)+$", "", s, flags=re.I)
    return s.strip()


def parse_basler_color(model: str | None) -> str | None:
    """Return Mono / Color from Basler model naming, or None if unknown."""
    if not model:
        return None
    raw = model.strip()

    if re.search(r"\(mono\)", raw, re.I):
        return "Mono"
    if re.search(r"\(color\)", raw, re.I):
        return "Color"
    if re.search(r"\bmono\b", raw, re.I) and "color" not in raw.lower():
        return "Mono"
    if re.search(r"\bcolor\b", raw, re.I):
        return "Color"

    base = _strip_model(raw)

    # dart BCON / board-level: mci=mono, mcc=color, bare mc=mono, bare cc=color
    if re.search(r"mcc$", base, re.I):
        return "Color"
    if re.search(r"mci$", base, re.I):
        return "Mono"
    # e.g. daA3840-30mc — digit may precede "mc"
    if re.search(r"(?<![A-Za-z])mc$", base, re.I):
        return "Mono"
    if re.search(r"(?<![ugk5mUGK5M])cc$", base, re.I):
        return "Color"

    # 5GigE: g5m / g5c
    m = re.search(r"g5([mc])$", base, re.I)
    if m:
        return "Mono" if m.group(1).lower() == "m" else "Color"

    # GMSL-style: mgm / mgc
    m = re.search(r"mg([mc])$", base, re.I)
    if m:
        return "Mono" if m.group(1).lower() == "m" else "Color"

    # Classic: um/uc, gm/gc, km/kc, cm/cc (CXP)
    m = re.search(r"[ugkc]([mc])$", base, re.I)
    if m:
        return "Mono" if m.group(1).lower() == "m" else "Color"

    return None


def parse_basler_series(model: str | None) -> str | None:
    if not model:
        return None
    m = model.strip()
    rules = [
        (r"^a2A", "ace 2"),
        (r"^acA", "ace"),
        (r"^boA", "boost"),
        (r"^daA", "dart"),
        (r"^dmA", "dart"),
        (r"^puA", "pulse"),
        (r"^meA", "med ace"),
    ]
    for pat, series in rules:
        if re.match(pat, m):
            return series
    return None
