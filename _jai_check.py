import json, glob, sys
sys.stdout.reconfigure(encoding='utf-8')
count = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    if 'sensor_library' in fname or 'ALL_' in fname:
        continue
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in data:
        if m.get('brand') == 'JAI' and m.get('sensor') == '定制':
            count += 1
            if count <= 10:
                print(repr(m.get('model')[:40]), m.get('interface',''), m.get('disclosure_level',''))
print('JAI 定制 total:', count)
