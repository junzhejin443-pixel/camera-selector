import re
from pathlib import Path

html = Path("scrapers/storage/raw/itek/_vital_vision_itek.html").read_text(
    encoding="utf-8", errors="replace"
)
print("len", len(html))
i = html.find("UA6M3ARGV")
print("snippet UA6:", html[i : i + 900] if i >= 0 else "not found")
i = html.find("TTS246")
print("snippet TTS246:", html[i : i + 700] if i >= 0 else "not found")
i = html.find("TS8M9SGV")
print("snippet TS8:", html[i : i + 700] if i >= 0 else "not found")
# count I-TEK
print("I-TEK count", html.count("I-TEK"))
print("IMX178 count", html.count("IMX178"))
