import json, glob, sys
sys.stdout.reconfigure(encoding='utf-8')
count = 0
total = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    if 'sensor_library' in fname or 'ALL_' in fname:
        continue
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in data:
        if '迈德威视' in (m.get('brand', '') or ''):
            total += 1
            if m.get('disclosure_level') == 'proprietary':
                count += 1
                if count <= 5:
                    print(repr(m.get('model', '')[:40]))
print('迈德威视 proprietary:', count, 'total:', total)
