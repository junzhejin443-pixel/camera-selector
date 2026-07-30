import json, glob, sys, re
sys.stdout.reconfigure(encoding='utf-8')

changes = 0

for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    changed = False

    for m in data:
        sensor = m.get('sensor') or ''
        brand = m.get('brand', '') or ''
        model = m.get('model', '') or ''
        u = sensor.upper()

        # ── Allied Vision (scraper contamination) → delete or fix ──
        if sensor == 'Allied Vision':
            # DALSA LA-CC/LA-CM series
            if 'LA-CC' in model or 'LA-CM' in model or 'LA-GC' in model or 'LA-GM' in model:
                m['sensor'] = 'Teledyne DALSA'
                m['sensor_manufacturer'] = 'Teledyne DALSA'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'scientific'
                m['sensor_confidence'] = 'high'
                m['sensor_source'] = 'public_datasheet'
                m['sensor_note'] = 'Allied Vision是品牌名误当传感器，实为DALSA线扫系列'
            # EoSens / Mikrotron CamMC series
            elif 'EoSens' in model or 'CAMMC' in model:
                m['sensor'] = 'Mikrotron/ON Semi'
                m['sensor_manufacturer'] = 'Mikrotron'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'Mikrotron相机，Allied Vision误识别为传感器'
            # 凌云光 / 微视 / others
            elif 'CB2000' in model or 'HK-A4000' in model:
                m['sensor'] = None
                m['disclosure_level'] = 'unknown'
                m['sensor_confidence'] = 'low'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '凌云光/微视型号，传感器信息缺失'
            else:
                m['sensor'] = None
                m['disclosure_level'] = 'unknown'
                m['sensor_confidence'] = 'low'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'Allied Vision为品牌名，非传感器，已剔除'
            changed = True
            changes += 1

        # ── GPixel brand contamination (from 图谱光电) ──
        if sensor in ('GPixel', 'Gpixel'):
            # 图谱光电: I3CMOS01300KMA → actual sensor embedded
            m_model = model.upper()
            # Gpixel sensors commonly in these series
            if 'I3CMOS01300' in m_model:
                m['sensor'] = 'Gpixel'
                m['sensor_manufacturer'] = 'Gpixel'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '图谱光电I3CMOS系列，外采Gpixel，型号待官网确认'
            elif 'ITR3CMOS00500' in m_model or 'ITR3CMOS01300' in m_model:
                m['sensor'] = 'Gpixel'
                m['sensor_manufacturer'] = 'Gpixel'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '图谱光电ITR3CMOS系列，外采Gpixel'
            elif 'IUA1300KMA' in m_model or 'IUA500KMA' in m_model:
                m['sensor'] = 'Gpixel'
                m['sensor_manufacturer'] = 'Gpixel'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '图谱光电IUA系列，外采Gpixel'
            elif 'sTDI' in m_model:
                m['sensor'] = 'Gpixel'
                m['sensor_manufacturer'] = 'Gpixel'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'scientific'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '图谱光电sTDI线扫系列，外采Gpixel TDI传感器'
            # 大华/海康 robot uses actual Gpixel sensors
            elif '大华' in brand or '海康' in brand:
                m['sensor_manufacturer'] = 'Gpixel'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '大华/海康外采Gpixel传感器'
            else:
                m['sensor_manufacturer'] = 'Gpixel'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'low'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'Gpixel品牌传感器，图谱光电外采'
            changed = True
            changes += 1

        # ── Aptina → ON Semiconductor MT9 series ──
        if sensor == 'Aptina':
            if 'ART' in model.upper() and 'ARTCAM' in model.upper():
                # ARTCAM series uses various MT9 / Aptina sensors
                m_model = model.upper()
                if 'ARTCAM-036' in model:
                    m['sensor'] = 'MT9M114'
                elif 'ARTCAM-1000' in model:
                    m['sensor'] = 'MT9M114'
                elif 'ARTCAM-130MI' in model:
                    m['sensor'] = 'MT9M114'
                elif 'ARTCAM-500MI' in model or 'ARTCAM-500' in model:
                    m['sensor'] = 'MT9M031'
                elif 'ARTCAM-134' in model:
                    m['sensor'] = 'AR0134'
                elif 'ARTCAM-1400' in model:
                    m['sensor'] = 'MT9M131'
                elif 'ARTCAM-200SN' in model or 'ARTCAM-300' in model:
                    m['sensor'] = 'MT9M114'
                else:
                    m['sensor'] = 'ON Semiconductor (Aptina)'
                m['sensor_manufacturer'] = 'ON Semiconductor'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'ARTRAY ARTCAM系列，Aptina=ON Semiconductor'
            elif 'PHO' in brand.upper() and 'Photonfocus' in brand:
                m['sensor'] = 'DR-2K-7'
                m['sensor_manufacturer'] = 'ON Semiconductor'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'scientific'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'Photonfocus Dragonfly系列，ON Semi线扫传感器'
            else:
                m['sensor_manufacturer'] = 'ON Semiconductor'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'low'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'Aptina被ON Semiconductor收购，实际型号待查'
            changed = True
            changes += 1

        # ── SONY Special → specific ICX/IMX ──
        if sensor in ('SONY Special', 'Sony ICX', 'Sony IMX236LLJ-C', 'Sony Pregius S IMX947'):
            # The real sensor is usually in sensor_raw or can be inferred
            raw = m.get('sensor_raw', '') or ''
            model_u = model.upper()

            # DALSA LA series with Sony ICX
            if 'LA-' in model and 'CC' in model:
                if '04K' in model or '08K' in model or '02K' in model:
                    # Line scan cameras use various sensors
                    if 'LA-CC-04K' in model or 'LA-GC-04K' in model:
                        m['sensor'] = 'Teledyne DALSA'
                        m['sensor_manufacturer'] = 'Teledyne DALSA'
                    else:
                        m['sensor'] = 'Teledyne DALSA'
                        m['sensor_manufacturer'] = 'Teledyne DALSA'
                    m['sensor_type'] = 'CMOS'
                    m['disclosure_level'] = 'scientific'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    m['sensor_note'] = 'Teledyne DALSA LA系列，Sony ICX标注为通用描述'
                else:
                    m['sensor'] = 'Teledyne DALSA'
                    m['sensor_manufacturer'] = 'Teledyne DALSA'
                    m['sensor_type'] = 'CMOS'
                    m['disclosure_level'] = 'scientific'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    m['sensor_note'] = 'DALSA LA系列'
            # CIS / illunis / 埃科 / Photometrics - use ICX sensors
            elif 'CIS' in brand or 'illunis' in brand or '埃科' in brand or 'Photometrics' in brand:
                # Check model for sensor hints
                if 'VCC-120' in model and 'CXP' in model:
                    m['sensor'] = 'ICX-674'
                elif 'CMV-120' in model:
                    m['sensor'] = 'Sony ICX'
                    m['sensor_confidence'] = 'low'
                else:
                    m['sensor'] = 'Sony ICX'
                    m['sensor_confidence'] = 'low'
                m['sensor_manufacturer'] = 'Sony'
                m['sensor_type'] = 'CCD'
                m['disclosure_level'] = 'public'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = f'Sony ICX CCD，品牌{brand}，型号待确认'
            # 图谱光电 SONY Special
            elif '图谱光电' in brand:
                # E3ISPM with SONY Special
                if 'E3ISPM' in model:
                    m['sensor'] = 'Sony Pregius S (型号待确认)'
                    m['sensor_manufacturer'] = 'Sony'
                    m['sensor_type'] = 'CMOS'
                    m['disclosure_level'] = 'public'
                    m['sensor_confidence'] = 'medium'
                    m['sensor_source'] = 'scraper'
                    m['sensor_note'] = '图谱光电SONY Special，Sony Pregius S系列，型号待官网确认'
                else:
                    m['sensor'] = 'Sony'
                    m['sensor_manufacturer'] = 'Sony'
                    m['sensor_confidence'] = 'low'
            # Emergent with IMX947 already correctly filled
            elif sensor == 'Sony Pregius S IMX947':
                pass  # already correct, skip
            else:
                m['sensor_manufacturer'] = 'Sony'
                m['sensor_type'] = 'CCD' if 'ICX' in sensor else 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
            changed = True
            changes += 1

        # ── SmartSens entries ──
        if 'SMARTSENS' in u or sensor == 'SmartSens':
            if 'SC410GS' in model:
                m['sensor'] = 'SmartSens SC410GS'
                m['sensor_manufacturer'] = 'SmartSens'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'high'
                m['sensor_source'] = 'verified'
                m['sensor_note'] = '思特威国产工业sensor'
            elif 'SCMOS03000KPB' in model:
                m['sensor'] = 'SmartSens SC3233'
                m['sensor_manufacturer'] = 'SmartSens'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'public'
                m['sensor_confidence'] = 'medium'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '图谱光电SCMOS03000KPB=SmartSens SC3233？待确认'
            elif 'MV-CL021' in model:
                m['sensor'] = 'SmartSens (型号待确认)'
                m['sensor_manufacturer'] = 'SmartSens'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'unknown'
                m['sensor_confidence'] = 'low'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = '海康CL系列用SmartSens，型号待确认'
            else:
                m['sensor_manufacturer'] = 'SmartSens'
                m['sensor_type'] = 'CMOS'
                m['disclosure_level'] = 'unknown'
                m['sensor_confidence'] = 'low'
                m['sensor_source'] = 'scraper'
                m['sensor_note'] = 'SmartSens品牌传感器，型号待确认'
            changed = True
            changes += 1

        # ── OV / OS04A10 / OV9732 / OV2710 (OmniVision) ──
        if u in ('OV04A10', 'OV4689', 'OV5640', 'OV9732', 'OV2710'):
            m['sensor_manufacturer'] = 'OmniVision'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'consumer_downgrade'
            m['sensor_confidence'] = 'high'
            m['sensor_source'] = 'public_datasheet'
            m['sensor_note'] = '消费/安防级CMOS降维工业应用'
            changed = True
            changes += 1

        # ── Misc CMOS / SCMOS / Special / LineScan / 定制 ──
        if sensor in ('Misc CMOS', 'SCMOS', 'Special', 'LineScan'):
            m['disclosure_level'] = 'unknown'
            m['sensor_confidence'] = 'low'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = '通用描述，非具体传感器型号'
            changed = True
            changes += 1

        # ── GLUX / GLUX9701BSI / GLUX1605BSI → Gpixel ──
        if 'GLUX' in u or 'GLUX' in sensor:
            m['sensor'] = 'Gpixel GLUX'
            m['sensor_manufacturer'] = 'Gpixel'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'public'
            m['sensor_confidence'] = 'high'
            m['sensor_source'] = 'public_datasheet'
            m['sensor_note'] = 'Gpixel GLUX系列传感器'
            changed = True
            changes += 1

        # ── ILX / TCD → Sony line scan ──
        if u.startswith('ILX') or u.startswith('TCD'):
            m['sensor_manufacturer'] = 'Sony'
            m['sensor_type'] = 'CCD'
            m['disclosure_level'] = 'public'
            m['sensor_confidence'] = 'medium'
            m['sensor_source'] = 'scraper'
            changed = True
            changes += 1

        # ── BG0703 → Bosch ──
        if sensor == 'BG0703':
            m['sensor'] = None
            m['disclosure_level'] = 'unknown'
            m['sensor_confidence'] = 'low'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = 'Bosch品牌/BG系列，疑似非图像传感器'
            changed = True
            changes += 1

        # ── E2V → Teledyne e2v ──
        if sensor == 'E2V' or u == 'E2V':
            m['sensor'] = 'Teledyne e2v'
            m['sensor_manufacturer'] = 'Teledyne e2v'
            m['sensor_type'] = 'CCD'
            m['disclosure_level'] = 'scientific'
            m['sensor_confidence'] = 'high'
            m['sensor_source'] = 'public_datasheet'
            changed = True
            changes += 1

        # ── VPS2163A → VPS (keep but mark) ──
        if 'VPS2163A' in sensor or sensor == 'VPS':
            m['sensor_manufacturer'] = 'Vision Components'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'proprietary'
            m['sensor_confidence'] = 'medium'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = 'Vision Components VPS系列，工业相机品牌'
            changed = True
            changes += 1

        # ── GB family sensors (CIS/OMDA) ──
        if sensor in ('BF3A03', 'GC0308', 'PS5230', 'PAS5130', 'MI2010'):
            m['sensor_manufacturer'] = 'OmniVision/Sharp'
            m['sensor_type'] = 'CMOS'
            m['disclosure_level'] = 'consumer_downgrade'
            m['sensor_confidence'] = 'low'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = '消费级图像传感器'
            changed = True
            changes += 1

        # ── China-made ──
        if sensor == 'China-made':
            m['sensor'] = None
            m['disclosure_level'] = 'unknown'
            m['sensor_confidence'] = 'low'
            m['sensor_source'] = 'scraper'
            m['sensor_note'] = '中国制造，无具体型号'
            changed = True
            changes += 1

    if changed:
        json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

print(f'Changes applied: {changes}')

# Final verification
from collections import Counter
dl_counts = Counter()
total = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    for m in data:
        total += 1
        dl = m.get('disclosure_level', '') or '(null)'
        dl_counts[dl] += 1

print(f'\nTotal cameras: {total}')
print('Disclosure level:')
for dl, cnt in dl_counts.most_common():
    print(f'  {dl:20s}  {cnt:5d}')

# Check unknown still present
unknown = [(m.get('sensor'), m.get('brand'))
             for fname in glob.glob('scrapers/storage/clean/*_cameras.json')
             for m in json.load(open(fname, encoding='utf-8', errors='replace'))
             if m.get('disclosure_level') == 'unknown' and m.get('sensor')]
print(f'\nRemaining unknown sensors: {len(unknown)}')
for s, b in sorted(set(unknown))[:20]:
    print(f'  {s!r}  ({b})')
