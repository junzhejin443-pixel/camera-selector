"""
Task 1+2+3: Extended sensor metadata enrichment + ToupTek cleanup + MindVision tagging
- Adds sensor_manufacturer, sensor_confidence, sensor_type, disclosure_level, sensor_source, sensor_note
- Batch-downgrades ToupTek sensor anomalies
- Tags MindVision consumer_downgrade sensors
"""
import json, glob, sys, re
sys.stdout.reconfigure(encoding='utf-8')

# ─────────────────────────────────────────────────────────
# Helper: infer sensor metadata from sensor name
# ─────────────────────────────────────────────────────────
def infer_sensor_metadata(sensor):
    """Return (manufacturer, type, disclosure_level, confidence, source, note) for a sensor name."""
    if not sensor:
        return ('', '', 'unknown', 'low', 'scraper', '无传感器信息')

    s = sensor.strip()
    u = s.upper()
    note = ''

    # ── Brand-as-sensor (D类) ──
    if s in ('SmartSens (型号待确认)',):
        return ('SmartSens', 'CMOS', 'unknown', 'low', 'scraper', '仅知品牌，型号待确认')
    if s in ('SmartSens',):
        return ('SmartSens', 'CMOS', 'unknown', 'low', 'scraper', '仅知品牌，建议补充具体料号')
    if s == 'Bosch':
        return ('Bosch', '', 'unknown', 'low', 'scraper', 'Bosch是汽车工业品牌非传感器，已剔除')
    if s == 'SNAKE':
        return ('Photonfocus', 'CMOS', 'public', 'medium', 'scraper', 'Photonfocus品牌传感器')
    if s == 'VPS':
        return ('', '', 'unknown', 'low', 'scraper', '视频处理系统代号，非传感器型号，已剔除')

    # ── Sony IMX family ──
    if u.startswith('IMX'):
        return ('Sony', 'CMOS', 'public', 'high', 'public_datasheet', note)

    # ── Sony ICX family ──
    if u.startswith('ICX'):
        return ('Sony', 'CCD', 'public', 'high', 'public_datasheet', note)

    # ── Gpixel families ──
    if u.startswith('GMAX'):
        return ('Gpixel', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('GSENSE'):
        return ('Gpixel', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('GSPRINT'):
        return ('Gpixel', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('XGS'):
        return ('Gpixel', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('GLUX'):
        return ('Gpixel', 'CMOS', 'public', 'medium', 'scraper', note)

    # ── ON Semiconductor families ──
    if u.startswith('CMV'):
        return ('ON Semiconductor', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('PYTHON'):
        return ('ON Semiconductor', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('AR0'):
        return ('ON Semiconductor', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('MT9') or u.startswith('MN'):
        return ('ON Semiconductor', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('KAI'):
        return ('Kodak/Truesense (ON Semi)', 'CCD', 'public', 'high', 'public_datasheet', note)

    # ── e2v families ──
    if u.startswith('EV76C'):
        return ('Teledyne e2v', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if u.startswith('EV2S'):
        return ('Teledyne e2v', 'CMOS', 'scientific', 'high', 'public_datasheet', '东芝泰力定制高速CMOS，科学级应用')
    if 'e2v' in u or 'CCD' in u:
        if 'Teledyne' in s or 'e2v' in u:
            return ('Teledyne e2v', 'CCD', 'scientific', 'high', 'public_datasheet', '科学级天文/光谱CCD')
        return ('Teledyne e2v', 'CCD', 'scientific', 'high', 'scraper', note)

    # ── ams/CMOSIS Dragster line-scan (NOT Teledyne DALSA — DALSA does not sell bare chips) ──
    if u.startswith('DR-') or re.match(r'^DR\d', u):
        return ('ams/CMOSIS', 'CMOS', 'public', 'high', 'public_datasheet', 'ams Dragster线扫系列')

    # ── OmniVision ──
    if u.startswith('OV') or 'OV' in u[:4]:
        return ('OmniVision', 'CMOS', 'consumer_downgrade', 'high', 'public_datasheet', '消费/安防级CMOS，降维工业应用')

    # ── Gpixel / Vieworks ──
    if u.startswith('ISX') or u.startswith('ISG'):
        return ('Vieworks', 'CMOS', 'public', 'high', 'public_datasheet', note)
    if 'Vieworks' in s:
        return ('Vieworks', 'CMOS', 'public', 'high', 'public_datasheet', note)

    # ── InGaAs / VOx ──
    if 'INGAAS' in u or 'FPA' in s:
        return ('InGaAs', 'InGaAs', 'scientific', 'high', 'public_datasheet', '短波红外探测器')
    if u.startswith('VOX'):
        return ('VOx', 'InGaAs', 'scientific', 'medium', 'scraper', note)

    # ── Scientific / Special CCD ──
    if 'EMCCD' in u:
        return ('Teledyne e2v', 'EMCCD', 'scientific', 'high', 'public_datasheet', '电子倍增CCD')
    if 'Intensified' in s:
        return ('Special', 'Intensified CCD', 'scientific', 'medium', 'scraper', '强化型CCD')
    if u.startswith('CCD') and len(u) < 20:
        return ('Various', 'CCD', 'scientific', 'medium', 'scraper', '科学级CCD')

    # ── Pixart LUX ──
    if u.startswith('LUX'):
        return ('Pixart', 'CMOS', 'public', 'medium', 'scraper', note)

    # ── KLI (KopIn) ──
    if u.startswith('KLI'):
        return ('KopIn', 'CMOS', 'public', 'medium', 'scraper', note)

    # ── SmartSens LI ──
    if u.startswith('LI-') or u.startswith('LI0'):
        return ('SmartSens/LI', 'CMOS', 'public', 'medium', 'scraper', 'SmartSens低功耗系列')

    # ── Spark SC ──
    if u.startswith('SC-') or re.match(r'^SC\d{3,4}', u):
        return ('Spark', 'CMOS', 'public', 'medium', 'scraper', note)

    # ── GenICam GL / GLT ──
    if u.startswith('GL-') or u.startswith('GLT'):
        return ('GenICam', 'CMOS', 'public', 'medium', 'scraper', 'GenICam标准传感器')

    # ── VITA ──
    if u.startswith('VITA'):
        return ('CMOSIS/VISTEK', 'CMOS', 'public', 'medium', 'scraper', note)

    # ── VR (Vision Components) ──
    if u.startswith('VR '):
        return ('Vision Components', 'CMOS', 'proprietary', 'high', 'public_datasheet', '厂商自研定制传感器')

    # ── Phantom ──
    if 'Vision Research' in s or 'Phantom' in s:
        return ('Vision Research (Teledyne)', 'CMOS', 'proprietary', 'high', 'proprietary', '高速摄像定制传感器，厂商不公开商业料号')

    # ── PI / Photometrics ──
    if 'Teledyne e2v' in s or u.startswith('CCD'):
        return ('Teledyne e2v', 'CCD', 'scientific', 'high', 'scientific_catalog', '科学级天文/光谱CCD，厂商内部料号')

    # ── Hamamatsu ──
    if 'Hamamatsu' in s:
        return ('Hamamatsu', 'InGaAs/CMOS', 'scientific', 'high', 'public_datasheet', note)

    # ── Teledyne DALSA custom / LACera ──
    if 'LACera' in s:
        return ('Teledyne', 'sCMOS', 'scientific', 'high', 'scientific_catalog', '科研级sCMOS传感器')
    if 'Photometrics' in s:
        return ('Teledyne Photometrics', 'CMOS', 'scientific', 'high', 'public_datasheet', note)

    # ── Custom / 定制 ──
    if s == '定制' or s.startswith('定制'):
        return ('', '', 'unknown', 'low', 'scraper', '客户定制传感器，型号不公开')

    # ── Misc ──
    if u in ('SCD', 'SCD CARDINAL 1280'):
        return ('SCD (Semiconductor Devices)', 'InGaAs', 'scientific', 'high', 'verified', '以色列SCD铟镓砷SWIR探测器')

    return ('', 'CMOS', 'unknown', 'low', 'scraper', note)


# ─────────────────────────────────────────────────────────
# Task 1: Add extended fields to ALL cameras
# ─────────────────────────────────────────────────────────
TOUPEK_DELETE = {
    # sensor_name -> reason for deletion (sensor -> None)
}
TOUPEK_BRAND_ONLY = {
    # sensor_name -> reason (sensor -> sensor_renamed or brand_only)
}

def process_camera(m, brand_override=''):
    """Add/overwrite sensor metadata fields on a camera dict. Returns True if changed."""
    sensor = m.get('sensor') or ''
    brand = brand_override or m.get('brand', '') or ''
    model = m.get('model', '') or ''
    changes = []

    # ── ToupTek special handling (Task 2) ──
    if '图谱光电' in brand:
        # IMX-06 family - delete
        if sensor in ('IMX-06',):
            m['sensor_note'] = '索尼无IMX-06规则，图谱内部代号混入，已剔除'
            m['sensor'] = None
            changes.append('delete IMX-06')
        # IMX followed by 2-digit (IMX-06 pattern) - delete
        if re.match(r'^IMX-\d{2}$', sensor):
            m['sensor_note'] = f'疑似内部代号（非标准IMX命名），已剔除: {sensor}'
            m['sensor'] = None
            changes.append(f'delete {sensor}')
        # OV-9732, OV-2710, OV-4689 -> OmniVision consumer
        if sensor in ('OV-9732', 'OV-2710', 'OV-4689'):
            m['sensor_manufacturer'] = 'OmniVision'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'consumer_downgrade'
            m['sensor_confidence'] = 'medium'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = '消费/安防级CMOS降维工业应用，图谱采集疑似污染'
            changes.append(f'downgrade {sensor}')
        # SC-xxxx series -> Spark
        if re.match(r'^SC-\d{4}', sensor):
            m['sensor_manufacturer'] = 'Spark'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'unknown'
            m['sensor_confidence'] = 'low'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = 'Spark CMOS，图谱采集疑似型号片段污染'
            changes.append(f'downgrade {sensor}')
        # GSPRINT / GLUX / GMAX -> Gpixel (keep but note)
        if sensor.startswith('GSPRINT') or sensor.startswith('GLUX') or sensor.startswith('GMAX'):
            m['sensor_manufacturer'] = 'Gpixel'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'public'
            m['sensor_confidence'] = 'medium'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = '图谱光电可能外采Gpixel传感器，型号待官网核实'
            changes.append(f'touptek_gpixel {sensor}')
        # SmartSens brand-only -> mark as unknown
        if sensor == 'SmartSens' or 'SmartSens' in sensor:
            m['sensor_manufacturer'] = 'SmartSens'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'unknown'
            m['sensor_confidence'] = 'low'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = '仅知品牌，型号待官网核实'
            changes.append(f'brand_only {sensor}')

    # ── MindVision special handling (Task 3) ──
    if '迈德威视' in brand and sensor:
        u = sensor.upper()
        # OmniVision sensors -> consumer_downgrade
        if u.startswith('OV') or u.startswith('OS'):
            m['sensor_manufacturer'] = 'OmniVision'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'consumer_downgrade'
            m['sensor_confidence'] = 'high'
            m['sensor_source'] = 'public_datasheet'
            m['sensor_note'] = '消费/安防级CMOS降维工业应用'
            changes.append(f'mindvision_downgrade {sensor}')
        # IMX-298 -> consumer_downgrade
        if u == 'IMX-298':
            m['sensor_manufacturer'] = 'Sony'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'consumer_downgrade'
            m['sensor_confidence'] = 'medium'
            m['sensor_source'] = 'public_datasheet'
            m['sensor_note'] = '消费级sensor降维工业应用'
            changes.append(f'mindvision_imx298 {sensor}')
        # SmartSens -> consumer_downgrade
        if 'SMARTSENS' in u or 'SC410' in u:
            m['sensor_manufacturer'] = 'SmartSens'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'public'
            m['sensor_confidence'] = 'high'
            m['sensor_source'] = 'verified'
            m['sensor_note'] = '思特威国产工业sensor'
            changes.append(f'mindvision_smartsens {sensor}')

    # ── General inference for cameras not handled above ──
    if 'sensor_manufacturer' not in m or not m.get('sensor_manufacturer'):
        manuf, stype, disclosure, confidence, source, note = infer_sensor_metadata(sensor)
        if manuf:
            m['sensor_manufacturer'] = manuf
            m['sensor_type'] = stype
            m['disclosure_level'] = disclosure
            m['sensor_confidence'] = confidence
            m['sensor_source'] = source
            if note and not m.get('sensor_note'):
                m['sensor_note'] = note
            if manuf or stype:
                changes.append(f'infer {sensor} -> {manuf}/{disclosure}')

    return changes


def apply_all():
    total_changes = 0
    cameras_processed = 0
    change_log = []

    for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
        brand_key = fname.split('/')[-1].replace('_cameras.json', '')
        data = json.load(open(fname, encoding='utf-8', errors='replace'))
        changed = False

        for m in data:
            cameras_processed += 1
            changes = process_camera(m, brand_override=brand_key)
            if changes:
                total_changes += len(changes)
                change_log.append((m.get('brand', ''), m.get('model', ''), changes))
                changed = True

        if changed:
            json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    return cameras_processed, total_changes, change_log


total, n_changes, log = apply_all()

print(f'Cameras processed: {total}')
print(f'Total field changes applied: {n_changes}')
print(f'\nChange log summary (first 50):')
for brand, model, changes in log[:50]:
    print(f'  [{brand} {model[:30]}] {" | ".join(changes)}')
if len(log) > 50:
    print(f'  ... and {len(log)-50} more entries')

# Verify
null_count = sum(1 for fname in glob.glob('scrapers/storage/clean/*_cameras.json')
                  for m in json.load(open(fname, encoding='utf-8', errors='replace'))
                  if not m.get('sensor'))
print(f'\nCameras with null sensor: {null_count}')
