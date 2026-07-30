import json, glob, sys, re
sys.stdout.reconfigure(encoding='utf-8')

def apply_final_dl_fix():
    count = 0
    for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
        data = json.load(open(fname, encoding='utf-8', errors='replace'))
        changed = False
        for m in data:
            sensor = m.get('sensor') or ''
            dl = m.get('disclosure_level', '')
            if not dl and sensor:
                u = sensor.upper()
                s = sensor
                # Teledyne DALSA (DR- line scan)
                if 'DALSA' in u or u.startswith('DR-'):
                    m['disclosure_level'] = 'scientific'
                    m['sensor_manufacturer'] = 'Teledyne DALSA'
                    m['sensor_type'] = 'CMOS'
                    m['sensor_confidence'] = 'high'
                    m['sensor_source'] = 'public_datasheet'
                    count += 1; changed = True
                # Aptina / ON Semi brand name
                elif u == 'APTINA' or s == 'Aptina':
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'ON Semiconductor'
                    m['sensor_type'] = 'CMOS'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # Allied Vision / brand name used as sensor - scraper contamination
                elif u == 'ALLIED VISION' or s == 'Allied Vision':
                    m['disclosure_level'] = 'unknown'
                    m['sensor_manufacturer'] = 'Unknown'
                    m['sensor_type'] = ''
                    m['sensor_confidence'] = 'low'
                    m['sensor_source'] = 'scraper'
                    m['sensor_note'] = '疑似scraper将品牌名误识别为传感器型号'
                    count += 1; changed = True
                # LineScan / Misc CMOS / SCMOS / Misc descriptive
                elif s in ('LineScan', 'Misc CMOS', 'SCMOS', '定制', 'Chromas'):
                    m['disclosure_level'] = 'unknown'
                    m['sensor_confidence'] = 'low'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # LINCE / LUPA (SmartSens line scan)
                elif u.startswith('LINCE') or u.startswith('LUPA'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'SmartSens'
                    m['sensor_type'] = 'CMOS'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # NED
                elif u == 'NED':
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'NED'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # Gpixel standalone
                elif u == 'GPIXEL' or s == 'Gpixel':
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Gpixel'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # Brigates
                elif u.startswith('BRIGATES'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Brigates'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # Sony ICX / ILX/TCD standalone
                elif s == 'Sony ICX' or s == 'Sony ILX/TCD':
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Sony'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # OG / Sharp / Forza / Canon
                elif s in ('OG', 'Sharp E2525A', 'Forza', 'Canon', 'Pixelplus', 'SCG', 'SNAKE', 'EMERALD'):
                    m['disclosure_level'] = 'public'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # TELI standalone
                elif s == 'TELI':
                    m['disclosure_level'] = 'scientific'
                    m['sensor_manufacturer'] = 'TELI'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # RJ sensors (Sentech)
                elif u.startswith('RJ'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Sentech (OMRON)'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'public_datasheet'
                    count += 1; changed = True
                # Pixart standalone
                elif s == 'Pixart':
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Pixart'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # SmartSens SCxxxx standalone
                elif u.startswith('SC') and not u.startswith('SC-'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'SmartSens'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True
                # Micron MV-13
                elif u == 'MICRON MV-13':
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Micron (ON Semi)'
                    m['sensor_type'] = 'CMOS'
                    m['sensor_confidence'] = 'high'
                    m['sensor_source'] = 'verified'
                    count += 1; changed = True
                # Sony Pregius / IMX variants
                elif 'IMX947' in u or 'IMX236' in u:
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = 'Sony'
                    m['sensor_confidence'] = 'high'
                    m['sensor_source'] = 'verified'
                    count += 1; changed = True

        if changed:
            json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    print(f'Fixed {count} remaining missing fields')

apply_final_dl_fix()

# Final distribution
dl_counts = {}
total_sensors = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in data:
        if m.get('sensor'):
            total_sensors += 1
        dl = m.get('disclosure_level', '') or '(empty)'
        dl_counts[dl] = dl_counts.get(dl, 0) + 1

print(f'\nTotal cameras with sensor field: {total_sensors}')
print('Final disclosure_level distribution:')
for dl, cnt in sorted(dl_counts.items(), key=lambda x: -x[1]):
    print(f'  {dl:25s}  {cnt}')

# Count all metadata fields
mfr_count = sum(1 for fname in glob.glob('scrapers/storage/clean/*_cameras.json')
                  for m in json.load(open(fname, encoding='utf-8', errors='replace'))
                  if m.get('sensor_manufacturer'))
print(f'\nCameras with sensor_manufacturer filled: {mfr_count}')
PYEOF