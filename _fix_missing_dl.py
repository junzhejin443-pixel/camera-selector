import json, glob, sys, re
sys.stdout.reconfigure(encoding='utf-8')

def fix_missing_fields():
    count = 0
    for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
        data = json.load(open(fname, encoding='utf-8', errors='replace'))
        changed = False
        for m in data:
            sensor = m.get('sensor') or ''
            dl = m.get('disclosure_level', '')

            if not dl and sensor:
                u = sensor.upper()
                if u.startswith('IMX'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Sony'
                    m['sensor_type'] = m.get('sensor_type') or 'CMOS'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    m['sensor_source'] = m.get('sensor_source') or 'public_datasheet'
                    count += 1; changed = True
                elif u.startswith('ICX'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Sony'
                    m['sensor_type'] = m.get('sensor_type') or 'CCD'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    m['sensor_source'] = m.get('sensor_source') or 'public_datasheet'
                    count += 1; changed = True
                elif u.startswith('GMAX') or u.startswith('GSENSE') or u.startswith('GSPRINT') or u.startswith('XGS'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Gpixel'
                    m['sensor_type'] = m.get('sensor_type') or 'CMOS'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    m['sensor_source'] = m.get('sensor_source') or 'public_datasheet'
                    count += 1; changed = True
                elif u.startswith('CMV') or u.startswith('PYTHON') or u.startswith('AR0') or u.startswith('MT9') or u.startswith('MN'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'ON Semiconductor'
                    m['sensor_type'] = m.get('sensor_type') or 'CMOS'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    m['sensor_source'] = m.get('sensor_source') or 'public_datasheet'
                    count += 1; changed = True
                elif u.startswith('KAI'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Kodak/Truesense (ON Semi)'
                    m['sensor_type'] = m.get('sensor_type') or 'CCD'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    m['sensor_source'] = m.get('sensor_source') or 'public_datasheet'
                    count += 1; changed = True
                elif u.startswith('EV76'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Teledyne e2v'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    count += 1; changed = True
                elif u.startswith('EV2S'):
                    m['disclosure_level'] = 'scientific'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Teledyne e2v'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    count += 1; changed = True
                elif u.startswith('LUX'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Pixart'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'medium'
                    count += 1; changed = True
                elif u.startswith('LI-') or u.startswith('LI0'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'SmartSens'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'medium'
                    count += 1; changed = True
                elif u.startswith('SC-') or re.match(r'^SC\d{3,4}', u):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Spark'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'medium'
                    count += 1; changed = True
                elif u.startswith('GL-') or u.startswith('GLT'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'GenICam'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'medium'
                    count += 1; changed = True
                elif u.startswith('VITA'):
                    m['disclosure_level'] = 'public'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'CMOSIS/VISTEK'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'medium'
                    count += 1; changed = True
                elif 'INGAAS' in u or 'FPA' in sensor:
                    m['disclosure_level'] = 'scientific'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'InGaAs'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'high'
                    count += 1; changed = True
                elif u.startswith('CCD'):
                    m['disclosure_level'] = 'scientific'
                    m['sensor_manufacturer'] = m.get('sensor_manufacturer') or 'Various'
                    m['sensor_confidence'] = m.get('sensor_confidence') or 'medium'
                    count += 1; changed = True
                elif '定制' in sensor:
                    m['disclosure_level'] = 'unknown'
                    m['sensor_confidence'] = 'low'
                    m['sensor_source'] = 'scraper'
                    count += 1; changed = True

        if changed:
            json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    print(f'Fixed {count} missing disclosure_level fields')

fix_missing_fields()

dl_counts = {}
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in data:
        dl = m.get('disclosure_level', '') or '(empty)'
        dl_counts[dl] = dl_counts.get(dl, 0) + 1

print('\nDisclosure level distribution:')
for dl, cnt in sorted(dl_counts.items(), key=lambda x: -x[1]):
    print(f'  {dl:25s}  {cnt}')

allied_count = sum(
    1 for fname in glob.glob('scrapers/storage/clean/*_cameras.json')
    for m in json.load(open(fname, encoding='utf-8', errors='replace'))
    if m.get('sensor') == 'Allied Vision'
)
print(f'\nCameras with sensor=Allied Vision: {allied_count}')
