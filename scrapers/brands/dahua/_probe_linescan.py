"""Probe iRAYPLE line-scan nav and list API."""
from __future__ import annotations

import json
from pathlib import Path

import requests

BASE = "https://www.irayple.com"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "dahua"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 Chrome/120",
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{BASE}/cn/product/vision?id=9&navId=115",
    }
)


def main() -> None:
    # first classification
    r = S.get(f"{BASE}/api/cn/vision/firstClassification?id=9", timeout=40)
    print("first", r.status_code)
    data = r.json()
    (OUT / "first_class_9.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)[:80000], encoding="utf-8"
    )

    def walk(nodes, depth=0):
        if not isinstance(nodes, list):
            if isinstance(nodes, dict):
                nodes = nodes.get("data") or nodes.get("list") or []
            else:
                return
        for n in nodes:
            if not isinstance(n, dict):
                continue
            name = n.get("name") or n.get("title") or n.get("navName")
            nid = n.get("id") or n.get("navId") or n.get("nid")
            print("  " * depth + f"{nid} {name}")
            kids = n.get("children") or n.get("child") or n.get("list") or []
            if kids:
                walk(kids, depth + 1)

    walk(data if isinstance(data, list) else data.get("data") or data)

    for nav in ["115", "106", "116", "117"]:
        r = S.get(
            f"{BASE}/api/cn/vision/childClassification?id={nav}", timeout=40
        )
        print(f"child {nav}", r.status_code, len(r.content))
        try:
            j = r.json()
            (OUT / f"child_{nav}.json").write_text(
                json.dumps(j, ensure_ascii=False, indent=2)[:50000], encoding="utf-8"
            )
            items = j.get("data") if isinstance(j, dict) else j
            if isinstance(items, list):
                for it in items[:20]:
                    print(
                        f"  child {it.get('id')} {it.get('name') or it.get('title')}"
                    )
        except Exception as e:
            print("  parse err", e)

        r2 = S.get(
            f"{BASE}/api/cn/vision/productListNew?id={nav}&attr=&page=1&type=",
            timeout=60,
        )
        print(f"list {nav}", r2.status_code, len(r2.content))
        try:
            j2 = r2.json()
            (OUT / f"list_{nav}_p001.json").write_text(
                json.dumps(j2, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            d = j2.get("data") if isinstance(j2, dict) else j2
            if isinstance(d, dict):
                print(
                    "  keys",
                    list(d.keys())[:15],
                    "total",
                    d.get("total") or d.get("count") or d.get("totalCount"),
                    "pages",
                    d.get("pages") or d.get("pageCount"),
                )
                ls = d.get("list_show") or d.get("listShow") or []
                print("  list_show", [(x.get("id"), x.get("name")) for x in ls[:15]])
                prods = d.get("list") or d.get("products") or d.get("data") or []
                if isinstance(prods, dict):
                    prods = prods.get("list") or prods.get("records") or []
                print("  n_page", len(prods) if isinstance(prods, list) else type(prods))
                if isinstance(prods, list) and prods:
                    p0 = prods[0]
                    print("  sample model", p0.get("model"), "id", p0.get("id"))
                    print("  item keys", list((p0.get("item") or {}).keys())[:20])
                    fmap = {str(x["id"]): x["name"] for x in ls if x.get("id")}
                    item = p0.get("item") or {}
                    for kid, val in item.items():
                        print(f"    {fmap.get(str(kid), kid)} = {val}")
        except Exception as e:
            print("  list err", e)


if __name__ == "__main__":
    main()
