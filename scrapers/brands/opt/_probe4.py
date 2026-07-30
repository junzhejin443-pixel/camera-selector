"""Call OPT TDES-encrypted product list APIs."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "opt"
BASE = "https://www.optmv.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/product/index5.html",
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
)


def tdes_encrypt(s: str) -> str:
    """Use node + OPT TDES.js to encrypt."""
    code = f"""
const fs=require('fs');const vm=require('vm');
const code=fs.readFileSync({json.dumps(str(OUT / 'TDES.js'))},'utf8');
const sb={{console}}; sb.window=sb; sb.global=sb; sb.self=sb;
vm.createContext(sb); vm.runInContext(code,sb,{{timeout:3000}});
const v={json.dumps(s)};
process.stdout.write(sb.TDES.encrypt(v));
"""
    r = subprocess.run(
        ["node", "-e", code],
        capture_output=True,
        text=True,
        timeout=10,
        cwd=str(OUT),
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stdout.strip()


def post_cmd(params: dict[str, str]) -> str:
    # encrypt all values
    parts = []
    for k, v in params.items():
        if k == "cmd":
            parts.append(f"cmd={v}")
        else:
            parts.append(f"{k}={tdes_encrypt(str(v))}")
    body = "&".join(parts)
    r = SESSION.post(f"{BASE}/Ajax/AjaxHandler_OPT.ashx", data=body, timeout=60)
    print("POST", params.get("cmd"), "status", r.status_code, "len", len(r.content))
    return r.text


def main() -> None:
    # encrypt smoke
    print("enc1", tdes_encrypt("1")[:40])

    # series pages may set #id
    for label, url in [
        ("cc1", f"{BASE}/content/details87_788.html"),
        ("ch1", f"{BASE}/content/details87_307.html"),
        ("cm1", f"{BASE}/content/details87_379481.html"),
        ("cam", f"{BASE}/product/camera.html"),
        ("idx5", f"{BASE}/product/index5.html"),
    ]:
        r = SESSION.get(url, timeout=40)
        soup = BeautifulSoup(r.text, "html.parser")
        # hidden inputs
        for inp in soup.find_all("input"):
            name = inp.get("id") or inp.get("name")
            if name and re.search(r"id|class|xl|系列", name, re.I):
                print(label, "input", name, inp.get("value"))
        # scripts with id=
        for sc in soup.find_all("script"):
            t = sc.string or ""
            if re.search(r"id['\"]?\s*[:=]|checkedxl|#id", t):
                print(label, "sc", t[:200].replace("\n", " "))
        text = r.text
        m = re.search(r"id=['\"]id['\"][^>]*value=['\"]([^'\"]*)", text)
        if m:
            print(label, "id value", m.group(1))
        # class ids
        m2 = re.findall(r"getClassID\(\)\s*\{\s*return\s*'(\d+)'", text)
        print(label, "classids", m2)

    please = "请选择"
    # try list with empty filters
    for cmd, extra in [
        ("glq_gyxj_searchlist", {"id": "", "xp": please, "fbl": please, "xpcc": please, "zl": please, "sjjk": please, "ys": please, "page": "1"}),
        ("glq_gyxj_searchlist1", {"id": "", "xp": please, "fbl": please, "xpcc": please, "zl": please, "sjjk": please, "ys": please, "page": "1"}),
        ("glq_search_data", {"id": "788", "page": "1"}),
        ("glq_search_data", {"id": "87", "page": "1"}),
        ("glq_search_data", {"id": "(88)", "page": "1"}),
        ("xxglq_xjxx_searchlist", {
            "id": "()", "xp": please, "fbl": please, "xpcc": please, "zl": please,
            "xpkhz": please, "sjjk": please, "ys": please, "gxjk": please, "page": "1",
        }),
        ("getLucenesSearch", {"key": "OPT-CC1", "page": "1"}),
        ("getptinfobyproid", {"id": "255082"}),
        ("getdowninfobyproid", {"id": "255082"}),
    ]:
        params = {"cmd": cmd, **extra}
        try:
            msg = post_cmd(params)
            (OUT / f"api_{cmd}_{list(extra.values())[0]}.txt").write_text(msg[:200000], encoding="utf-8", errors="replace")
            # try parse
            try:
                # msg may be {state:1,...} with unquoted keys? 
                fixed = msg
                if fixed.startswith("{") and "'" not in fixed[:20]:
                    # maybe already json-ish with unquoted keys
                    fixed2 = re.sub(r"([{,])\s*([a-zA-Z_]+)\s*:", r'\1"\2":', fixed)
                    fixed2 = fixed2.replace("'", '"')
                    obj = json.loads(fixed2)
                else:
                    obj = json.loads(msg)
                print("  state", obj.get("state"), "keys", list(obj.keys())[:10])
                for k in ("info", "list", "page"):
                    if k in obj:
                        val = obj[k]
                        if isinstance(val, str):
                            # try unescape unicode %uXXXX
                            try:
                                from urllib.parse import unquote
                                val_u = unquote(val.replace("%u", "\\u").encode().decode("unicode_escape") if False else val)
                            except Exception:
                                val_u = val
                            # JS unescape %uXXXX
                            def js_unescape(s: str) -> str:
                                def repl(m):
                                    return chr(int(m.group(1), 16))
                                s = re.sub(r"%u([0-9a-fA-F]{4})", repl, s)
                                s = re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
                                return s
                            val_u = js_unescape(val)
                            print(f"  {k}[:300]=", val_u[:300].replace("\n", " "))
                            if k == "list" and "OPT-" in val_u:
                                mods = re.findall(r"OPT-[A-Z0-9\-]+", val_u)
                                print("  models", len(set(mods)), list(set(mods))[:10])
            except Exception as e:
                print("  parse fail", e, "raw", msg[:200])
        except Exception as e:
            print("  call fail", cmd, e)


if __name__ == "__main__":
    main()
