"""Parse OPT list table HTML from API."""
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
    code = (
        "const fs=require('fs');const vm=require('vm');"
        f"const code=fs.readFileSync({json.dumps(str(OUT / 'TDES.js'))},'utf8');"
        "const sb={console};sb.window=sb;sb.global=sb;sb.self=sb;"
        "vm.createContext(sb);vm.runInContext(code,sb,{timeout:3000});"
        f"process.stdout.write(sb.TDES.encrypt({json.dumps(s)}));"
    )
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return r.stdout.strip()


def js_unescape(s: str) -> str:
    s = re.sub(r"%u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
    return s


def extract_field(msg: str, name: str) -> str:
    # list: '%3C...'  or list: "%3C..."
    m = re.search(rf"{name}:\s*'((?:\\'|[^'])*)'", msg)
    if not m:
        m = re.search(rf'{name}:\s*"((?:\\"|[^"])*)"', msg)
    if not m:
        return ""
    return js_unescape(m.group(1).replace("\\'", "'").replace('\\"', '"'))


def post_list(cmd: str, fields: dict[str, str]) -> tuple[str, str]:
    parts = [f"cmd={cmd}"]
    for k, v in fields.items():
        parts.append(f"{k}={tdes_encrypt(str(v))}")
    r = SESSION.post(BASE + "/Ajax/AjaxHandler_OPT.ashx", data="&".join(parts), timeout=90)
    print("status", r.status_code, "len", len(r.text), "cmd", cmd)
    if r.status_code != 200:
        return "", ""
    return extract_field(r.text, "list"), extract_field(r.text, "page")


def parse_rows(html: str) -> list[dict]:
    # response is tr fragments without table wrapper
    soup = BeautifulSoup("<table>" + html + "</table>", "html.parser")
    rows = []
    for tr in soup.find_all("tr"):
        item = {}
        for td in tr.find_all("td"):
            key = td.get("data-title") or ""
            val = td.get_text(" ", strip=True)
            a = td.find("a", href=True)
            if a and "href" not in item:
                item["url"] = a["href"]
                if not val:
                    val = a.get_text(" ", strip=True)
            if key:
                item[key] = val
            elif "model" not in item and re.search(r"OPT-", val, re.I):
                item["型号"] = val
        if item:
            rows.append(item)
    return rows


def main() -> None:
    please = "请选择"
    # area-scan series only
    sid = "(788,307,379481)"
    all_rows: list[dict] = []
    for page in range(1, 30):
        lst, page_html = post_list(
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
                "page": str(page),
            },
        )
        if not lst or "OPT-" not in lst and "系列" not in lst:
            print("empty page", page)
            if page == 1:
                print("list head", lst[:500])
            break
        (OUT / f"list_page_{page}.html").write_text(lst, encoding="utf-8", errors="replace")
        rows = parse_rows(lst)
        print(f"page {page}: rows={len(rows)} keys={list(rows[0].keys()) if rows else None}")
        if rows:
            print(" sample", rows[0])
        all_rows.extend(rows)
        # pagination stop
        if page_html and "下一页" not in page_html and page > 1:
            # still check if fewer rows
            pass
        if len(rows) < 5:
            break
        # if page links max
        pages = re.findall(r"searchlist\((\d+)", page_html) if page_html else []
        if pages:
            maxp = max(int(x) for x in pages)
            print(" max page", maxp)
            if page >= maxp:
                break
        elif page >= 15:
            break

    print("TOTAL", len(all_rows))
    mods = [r.get("型号") or r.get("model") for r in all_rows]
    print("models", [m for m in mods if m][:20], "n=", len([m for m in mods if m]))
    (OUT / "list_all_rows.json").write_text(
        json.dumps(all_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
