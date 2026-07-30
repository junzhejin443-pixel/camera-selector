"""Call OPT camera list with correct series ids from camera.html."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "opt"
BASE = "https://www.optmv.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/product/camera.html",
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": BASE,
    }
)


def tdes_encrypt(s: str) -> str:
    code = f"""
const fs=require('fs');const vm=require('vm');
const code=fs.readFileSync({json.dumps(str(OUT / 'TDES.js'))},'utf8');
const sb={{console}}; sb.window=sb; sb.global=sb; sb.self=sb;
vm.createContext(sb); vm.runInContext(code,sb,{{timeout:3000}});
process.stdout.write(sb.TDES.encrypt({json.dumps(s)}));
"""
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stdout.strip()


def js_unescape(s: str) -> str:
    def u(m):
        return chr(int(m.group(1), 16))

    s = re.sub(r"%u([0-9a-fA-F]{4})", u, s)
    s = re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
    return s


def parse_loose_json(msg: str) -> dict:
    # {state: 1,list: '...', page: '...'}
    fixed = re.sub(r"([{,])\s*([a-zA-Z_]+)\s*:", r'\1"\2":', msg.strip())
    # values are single-quoted strings often
    if "'" in fixed and '"' not in fixed[10:30]:
        # replace '...' carefully
        fixed = fixed.replace("'", '"')
    return json.loads(fixed)


def post_cmd(cmd: str, fields: dict[str, str]) -> dict:
    parts = [f"cmd={cmd}"]
    for k, v in fields.items():
        parts.append(f"{k}={tdes_encrypt(str(v))}")
    body = "&".join(parts)
    r = SESSION.post(f"{BASE}/Ajax/AjaxHandler_OPT.ashx", data=body, timeout=90)
    print(f"POST {cmd} keys={list(fields.keys())} status={r.status_code} len={len(r.content)}")
    if r.status_code != 200:
        print("  body", r.text[:150])
        return {}
    try:
        obj = parse_loose_json(r.text)
    except Exception as e:
        print("  parse fail", e, r.text[:200])
        # manual extract
        m = re.search(r"state:\s*([^,}]+)", r.text)
        print("  state raw", m.group(1) if m else None)
        return {"_raw": r.text}
    for k, v in obj.items():
        if isinstance(v, str) and ("%" in v or len(v) > 20):
            u = js_unescape(v)
            obj[k] = u
            print(f"  {k}:", u[:250].replace("\n", " "))
        else:
            print(f"  {k}:", v)
    return obj


def main() -> None:
    # inspect camera.html fully for id defaults
    r = SESSION.get(f"{BASE}/product/camera.html", timeout=40)
    (OUT / "camera.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    for inp in soup.find_all("input"):
        print("input", inp.get("id"), inp.get("name"), inp.get("value"), inp.get("type"))
    # initial script calls
    for sc in soup.find_all("script"):
        t = sc.string or ""
        if "glq_" in t or "xxglq_" in t or "searchlist" in t:
            print("SCRIPT:\n", t[:2000])

    please = "请选择"
    # area-scan series ids only (exclude line CL1 253591)
    series_ids = [
        "(788)",
        "(307)",
        "(379481)",
        "(788,307,379481)",
        "788,307,379481",
        "(788,307,379481,253591)",
    ]
    for sid in series_ids:
        obj = post_cmd(
            "xxglq_xjxx_searchlist",
            {
                "id": sid,
                "xp": please,
                "fbl": please,
                "xpcc": please,
                "zl": please,
                "xpkhz": please,
                "sjjk": please,
                "ys": please,
                "gxjk": please,
                "page": "1",
            },
        )
        lst = obj.get("list") or ""
        if "OPT-" in lst or "table" in lst.lower() or "型号" in lst:
            (OUT / f"list_xjxx_{re.sub(r'[^0-9,]', '', sid)}.html").write_text(
                lst, encoding="utf-8", errors="replace"
            )
            mods = re.findall(r"OPT-[A-Z0-9\-]+", lst)
            print("  MODELS", len(set(mods)), list(sorted(set(mods)))[:15])
            # print table header
            soup2 = BeautifulSoup(lst, "html.parser")
            tables = soup2.find_all("table")
            print("  tables", len(tables))
            if tables:
                for tr in tables[0].find_all("tr")[:5]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    print("  ", cells)

    # also glq_gyxj with series id
    for sid in ["(788)", "788", ""]:
        obj = post_cmd(
            "glq_gyxj_searchlist",
            {
                "id": sid,
                "xp": please,
                "fbl": please,
                "xpcc": please,
                "zl": please,
                "sjjk": please,
                "ys": please,
                "page": "1",
            },
        )
        lst = obj.get("list") or ""
        if "OPT-" in lst:
            mods = re.findall(r"OPT-[A-Z0-9\-]+", lst)
            print(" gyxj MODELS", len(set(mods)))
            (OUT / f"list_gyxj_{sid}.html").write_text(lst, encoding="utf-8", errors="replace")


if __name__ == "__main__":
    main()
