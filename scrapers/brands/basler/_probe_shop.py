import json
import re
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "basler_probe"
r = requests.get(
    "https://www.baslerweb.com/en/shop/aca2440-75um/",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
)
text = r.text
(OUT / "shop_aca2440-75um.html").write_text(text, encoding="utf-8")
print("len", len(text))

for key in ["pixel_size", "sensor_resolution", "sensor_shutter", "sensor_monocolor", "lens_mount"]:
    i = text.lower().find(key)
    print(key, "idx", i)
    if i >= 0:
        print(text[max(0, i - 100) : i + 200].replace("\n", " ")[:350])
        print("---")

# application/ld+json
for m in re.findall(
    r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', text, re.I | re.S
):
    print("ld+json", m[:400])
