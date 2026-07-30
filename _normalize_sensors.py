import json, glob, sys, re
sys.stdout.reconfigure(encoding='utf-8')

def normalize_round3(sensor):
    if not sensor:
        return sensor
    s = sensor.strip()

    # ---- True garbage ----
    if s in ('--', '5', '16', 'HK', 'CMOS', 'BSI', 'SS', 'HR', 'Special', 'SONY', 'China-made'):
        return None  # delete

    # ---- MN color suffixes ----
    if re.match(r'^MN-34', s):
        return 'MN-34230'

    # ---- GSENSE base ----
    if re.match(r'^GSENSE', s):
        base = re.sub(r'-(?:BSI|PSI|E|S)$', '', s)
        return base

    # ---- GSPRINT suffix ----
    if re.match(r'^GSPRINT', s):
        base = re.sub(r'-(?:BSI|CUSTOM_28um)$', '', s)
        return base

    # ---- GLUX variants ----
    if re.match(r'^GLUX', s):
        return 'GLUX'

    # ---- Teledyne e2v CCD family ----
    if 'e2v' in s and 'CCD' in s:
        return 'Teledyne e2v CCD'
    if 'Back-illuminated AIMO CCD' in s or 'eXcelon' in s:
        return 'Teledyne e2v CCD'
    if s == 'Teledyne e2v CCD' or s.startswith('Teledyne e2v CCD'):
        return 'Teledyne e2v CCD'
    if 'Teledyne DALSA' in s:
        return 'Teledyne DALSA'
    if 'Teledyne Photometrics' in s:
        return 'Teledyne Photometrics'
    if 'Teledyne VisGaAs' in s or 'VisGaAs' in s:
        return 'InGaAs'
    if 'Teledyne MCT' in s:
        return 'Teledyne MCT'
    if 'Teledyne LACera' in s:
        return 'Teledyne LACera'
    if 'Teledyne e2v' in s:
        return 'Teledyne e2v CCD'

    # ---- InGaAs ----
    if 'InGaAs' in s or 'IRNova' in s or 'T2SL' in s or 'eSWIR' in s:
        return 'InGaAs'
    if s == 'FPA-320X256':
        return 'InGaAs'

    # ---- EMCCD ----
    if 'EMCCD' in s:
        return 'EMCCD'

    # ---- VOx ----
    if s.startswith('VOx'):
        return 'VOx'

    # ---- Line scan descriptors ----
    if s in ('UV', '5M', '8.5M', '堆栈式BSI', 'BSI sCMOS TDI', '定制CMOS', '定制Sensor', '定制InGaAs', '定制高速传感器'):
        return '定制'

    # ---- NED ----
    if 'NED' in s or 'Ryugan' in s:
        return 'NED'

    # ---- Misc CMOS one-offs ----
    if s in ('Pixelplus PV4209K', 'Pixelplus'):
        return 'Pixelplus'
    if s in ('SCG',):
        return 'SCG'
    if s in ('Misc CMOS',):
        return 'Misc CMOS'
    if s in ('GMAX', 'Gpixel', 'GPixel'):
        return 'Gpixel'
    if s in ('APTINA', 'ONSEMI'):
        return 'Aptina'
    if s == 'SONY-BASED':
        return 'Sony'
    if s == 'SNAKE':
        return 'SNAKE'
    if s == 'Canon':
        return 'Canon'
    if s == 'TELI':
        return 'TELI'
    if s == 'VPS':
        return 'VPS'
    if s == 'PIXART':
        return 'Pixart'

    # ---- IMX-411 typo ----
    if 'IM\xd7' in s or 'IM×' in s:
        return 'IMX-411'

    # ---- Cxxxx Hamamatsu camera series ----
    if re.match(r'^C(10000|11800|12300|14300|14960|17300)', s):
        return 'Hamamatsu'

    # ---- Allied Vision ----
    if re.match(r'^AM41', s):
        return 'AM41'

    # ---- Vieworks ----
    if s == 'Vieworks':
        return 'Vieworks'
    if 'Vieworks' in s:
        return 'Vieworks Hybrid TDI'

    # ---- VR (Vision Components) ----
    if s.startswith('VR '):
        return s  # keep full VR names

    # ---- SmartSens ----
    if s == 'SmartSens':
        return 'SmartSens'

    # ---- Line scan category ----
    if s in ('LineScan',):
        return 'LineScan'

    # ---- EV76C-661 residual ----
    if s == 'EV76C-661':
        return 'EV76C-661'

    # ---- Custom descriptors ----
    if 'mm Customize' in s:
        return '定制'

    return s

# Apply
updated = deleted = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    changed = False
    for m in data:
        old = m.get('sensor', '')
        if old:
            new = normalize_round3(old)
            if new is None:
                m['sensor'] = None
                deleted += 1
                changed = True
            elif new != old:
                m['sensor'] = new
                updated += 1
                changed = True
    if changed:
        json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

print(f'Round 3: {updated} renamed, {deleted} cleared')

# Final count
final = {}
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    d = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in d:
        s = m.get('sensor')
        if s:
            final[s] = final.get(s, 0) + 1

print(f'\nUnique sensors final: {len(final)}')

# Print all grouped by vendor
from collections import defaultdict
by_vendor = defaultdict(list)
for s, cnt in final.items():
    upper = s.upper()
    if s.startswith('IMX'):
        by_vendor['Sony IMX'].append((s, cnt))
    elif s.startswith('ICX'):
        by_vendor['Sony ICX'].append((s, cnt))
    elif s.startswith('GMAX') or s.startswith('GSENSE') or s.startswith('GSPRINT') or s.startswith('XGS') or s in ('Gpixel', 'GLUX'):
        by_vendor['Gpixel'].append((s, cnt))
    elif re.match(r'^(CMV|PYTHON|EV76|EV2S|MT9|AR0|MN)', s):
        by_vendor['ON Semi'].append((s, cnt))
    elif s.startswith('定制'):
        by_vendor['定制/Custom'].append((s, cnt))
    elif 'InGaAs' in s or 'FPA' in s or s in ('VOx', 'Hamamatsu'):
        by_vendor['InGaAs/Hamamatsu'].append((s, cnt))
    elif 'Teledyne' in s or 'e2v' in s:
        by_vendor['Teledyne'].append((s, cnt))
    elif re.match(r'^(GL-|GLT-|VITA|KAI|LINCE|LUX|LI|KLI|SC-|SCG|SCD)', s) or s in ('Gobi-640', 'ISX017', 'ISG1307', 'ISG4006', 'Brigates_16K_TDI', 'Vieworks', 'Vieworks Hybrid TDI', 'VPS', 'Pixelplus', 'SmartSens', 'Chromas'):
        by_vendor['Other Brands'].append((s, cnt))
    else:
        by_vendor['Misc'].append((s, cnt))

for vendor, sensors in sorted(by_vendor.items(), key=lambda x: -sum(c for _, c in x[1])):
    total = sum(c for _, c in sensors)
    print(f'\n=== {vendor} ({total}x, {len(sensors)} types) ===')
    for s, cnt in sorted(sensors, key=lambda x: -x[1]):
        print(f'  {cnt:4d}x  {s}')
