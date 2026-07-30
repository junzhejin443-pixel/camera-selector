import json
from pathlib import Path

blocks = json.loads(
    Path("scrapers/storage/raw/gpixel/all_spec_blocks.json").read_text(encoding="utf-8")
)
for b in blocks:
    m = b.get("_model")
    if m in {
        "GL0402",
        "GL0816",
        "GL7008",
        "GLT5008BSI",
        "GLT5016BSI",
        "GLR1002BSI-S",
        "GL3516",
    }:
        print("\n====", m)
        for k, v in b.items():
            if k.startswith("_") and k not in {"_description"}:
                continue
            print(f"  {k}: {v!r}"[:160])
