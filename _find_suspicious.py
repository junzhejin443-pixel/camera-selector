import json, glob, sys
sys.stdout.reconfigure(encoding='utf-8')

sensor_info = {}

for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    brand_file = fname.split('/')[-1].replace('_cameras.json', '')
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in data:
        s = m.get('sensor') or ''
        if not s:
            continue
        if s not in sensor_info:
            sensor_info[s] = {'count': 0, 'brands': set(), 'no_series': 0, 'samples': []}
        sensor_info[s]['count'] += 1
        sensor_info[s]['brands'].add(m.get('brand', brand_file) or brand_file)
        if not m.get('series'):
            sensor_info[s]['no_series'] += 1
        if len(sensor_info[s]['samples']) < 3:
            sensor_info[s]['samples'].append({
                'model': m.get('model', ''),
                'brand': m.get('brand', brand_file),
                'series': m.get('series', ''),
                'url': m.get('url', ''),
                'res_w': m.get('res_w'),
                'res_h': m.get('res_h'),
                'pixel_um': m.get('pixel_um'),
                'interface': m.get('interface', ''),
            })

suspicious = []
for s, info in sensor_info.items():
    no_series_ratio = info['no_series'] / info['count'] if info['count'] > 0 else 1
    if info['count'] <= 3 or (no_series_ratio > 0.5 and info['count'] <= 10):
        suspicious.append({
            'sensor': s,
            'count': info['count'],
            'brands': ', '.join(sorted(info['brands'])),
            'no_series_ratio': f'{no_series_ratio:.0%}',
            'samples': info['samples']
        })

print(f'Total sensors: {len(sensor_info)}')
print(f'Suspicious sensors: {len(suspicious)}')
print()
for item in sorted(suspicious, key=lambda x: (x['count'], x['sensor'])):
    print(f'=== [{item["count"]}x] {item["sensor"]} ===')
    print(f'    brands: {item["brands"]}')
    print(f'    no_series: {item["no_series_ratio"]}')
    for sample in item['samples']:
        miss = '(缺失)' if not sample['series'] else ''
        url = sample['url'] or ''
        print(f'    - {sample["brand"]} | {sample["model"]} | series={sample["series"] or miss}')
        print(f'      res={sample["res_w"]}x{sample["res_h"]} pixel={sample["pixel_um"]} interface={sample["interface"]}')
        if url:
            print(f'      {url}')
    print()
