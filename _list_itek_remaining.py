"""List remaining iTek area camera sensor gaps vs Vital Vision."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
import json

cams = json.loads(Path("scrapers/storage/clean/itek_cameras.json").read_text(encoding="utf-8"))
html = Path("scrapers/storage/raw/itek/_vital_vision_itek.html").read_text(
    encoding="utf-8", errors="replace"
)

vital: dict[str, str | None] = {}
pat = re.compile(
    r">([A-Z]{2}[A-Z0-9][A-Z0-9\-/]*)\s*</a>\s*</td>\s*"
    r'<td class="column-3">[^<]*</td>\s*'
    r'<td class="column-4">([^<]*)</td>',
    re.I,
)
for m in pat.finditer(html):
    model = m.group(1).strip()
    sens = m.group(2).strip()
    vital[model] = None if sens in {"-", "–", "—", ""} else sens


def strip_mc(model: str) -> str:
    m = re.sub(r"/[MC]$", "", model)
    return re.sub(r"(?<=\d)[MC]$", "", m)


def find_v(model: str) -> tuple[str | None, object]:
    cands = [model, re.sub(r"/[MC]$", "", model)]
    base = re.sub(r"/[MC]$", "", model)
    if re.search(r"[MC]$", base):
        cands += [base, base[:-1] + "M", base[:-1] + "C", base[:-1]]
    for c in cands:
        if c in vital:
            return c, vital[c]
    sb = strip_mc(model)
    for vk, vs in vital.items():
        if strip_mc(vk) == sb:
            return vk, vs
    return None, "NO_VITAL"


cats: dict[str, list] = defaultdict(list)
for c in cams:
    m = c.get("model") or ""
    sens = c.get("sensor")
    conf = c.get("sensor_confidence") or ""
    src = (c.get("_sensor_source") or c.get("sensor_source") or "")[:50]
    vk, vs = find_v(m)
    if vk is None:
        cats["1_代理未上架"].append((m, sens, conf, src))
    elif vs is None:
        if sens:
            cats["2_代理空白_库内有芯片"].append((m, sens, conf, src))
        else:
            cats["3_代理空白_库内也空"].append((m, sens, conf, src))
    else:
        sn = (sens or "").upper().replace(" ", "")
        vn = str(vs).upper().replace(" ", "")
        # normalize IMXxxx
        def core(x: str) -> str:
            mm = re.match(r"(IMX\d+|GMAX\d+|GSPRINT\d+|CMV\d+|PYTHON\d+|LI\d+\w*|120MXS\w*)", x, re.I)
            return mm.group(1).upper() if mm else x

        if sn and core(sn) == core(vn):
            cats["4_代理有PN_已对齐"].append((m, sens, conf, f"vital={vs}"))
        else:
            cats["5_代理有PN_不一致"].append((m, sens, conf, f"vital={vs}"))

print("total", len(cams))
for k in sorted(cats):
    print(f"\n## {k} ({len(cats[k])})")
    for row in sorted(cats[k], key=lambda x: x[0] or ""):
        s = row[1] if row[1] else "(空)"
        print(f"  {row[0]:30s}  sensor={s:22s}  conf={row[2] or '-':12s}  {row[3]}")
