import json, glob, sys, re
sys.stdout.reconfigure(encoding='utf-8')

# ============================================================
# 核查结论修正映射
# ============================================================
# 格式: (brand_keyword, model_keyword): old_sensor -> new_sensor
# brand_keyword 为空表示匹配任意品牌

# 1. 已确认的真实传感器（修正/补全）
CONFIRMED_FIXES = [
    # (brand, model_substr_or_empty, old, new, note)
    ('', 'D-1.2A150', 'SCD', 'SCD Cardinal 1280', 'Adimec DIAMOND SWIR, SCD以色列产铟镓砷探测器'),
    ('', 'Solis B518', 'GSENSE', 'GSENSE-2020', '深视智能, 长光辰芯Gpixel GSENSE-2020'),
    ('', 'MV-SUA403', 'SC410GS', 'SmartSens SC410GS', '迈德威视, 思特威400万像素全局快门'),
    ('', 'Cube2CGE', 'Micron', 'Micron MV-13', 'AVT legacy, 安森美收购前Micron 1.3MP 12μm'),
    ('', 'DMK 33GX236', 'IMX-236', 'Sony IMX236LLJ-C', '映美精官方白皮书, 1/2.8英寸 2.3MP 2.8μm滚动快门'),
    ('', 'B4821', 'KAI-16050', 'KAI-16050 (Truesense/ONSemi)', 'Imperx Bobcat, 32.36mm interline CCD 4920×3280 5.5μm'),
    ('', 'HZ-25000', 'IMX-947', 'Sony Pregius S IMX947', 'Emergent ZENITH官方白皮书, 26MP 5136×5136 5.48μm背照式全局快门'),
    ('', 'Phantom Flex4K', 'VR 9.4MP Global Shutter', 'Vision Research Custom CMOS', '厂商自研闭环, 官方统称无公开料号'),
    ('', 'Phantom Miro N5', 'VR Ultra-mini CMOS', 'Vision Research Custom CMOS', '同上'),
    ('', 'Phantom VEO-E', 'VR 4MP FSI CMOS', 'Vision Research Custom CMOS', '同上'),
    ('', 'PM4-256', 'CCD30-11', 'Teledyne e2v CCD30-11', 'PI-MAX 4光谱仪, e2v科学级天文CCD'),
    ('', 'SOP-2048B', 'CCD230-42', 'Teledyne e2v CCD230-42', 'SOPHIA光谱仪, e2v科学级背照式CCD'),
    ('', 'SCION-MCT', 'Teledyne MCT', 'Teledyne e2v MCT', 'SCION系列, e2v制冷型MCT传感器'),
    ('', 'Evolve 10', 'CCD351', 'Teledyne e2v CCD351', 'Evolve科学相机, e2v 10μm像素CCD'),
    ('', 'EX370BMG', 'EV2S-36MB', 'EV2S-36MB (e2v)', 'TELI EX系列, 东芝泰力官方使用e2v大面阵CMOS'),
    ('', 'EX670AMCG', 'EV2S-67MC', 'EV2S-67MC (e2v)', '同上, 8192×8192超大靶面'),
]

# 2. 确认剔除的无效数据（设为 None 或替换为标注不明确）
INVALID_DELETE = [
    # (brand, model_substr, old_sensor, reason)
    ('', 'SCMOS00920KPA', 'Bosch', '网页标签串扰, Bosch是汽车工业品牌非传感器'),
    ('', 'SR557MMA', 'VPS', '视频处理系统代号, 非传感器型号'),
    ('', 'E10ISPM50000KPA', 'IMX-06', '索尼无IMX-06命名规则, 图谱内部代号混入'),
    # 图谱光电所有 IMX-06 / IMX-147 / IMX-482 等疑似内部代号
]

# 3. 需要标记为"型号缺失/仅知品牌"的
BRAND_ONLY_FIXES = [
    # 这些传感器只知品牌, 真实型号缺失
    ('SmartSens', '', '', '仅知品牌, 需补充具体料号'),
    ('Micron', '', '', '仅知品牌, 需补充具体料号'),
    ('Bosch', '', '', '仅知品牌, 非传感器型号'),
    ('SCD', '', '', '仅知品牌, 需补充具体料号'),
]

def apply_fixes():
    total = 0
    fixes_applied = []
    deleted = []
    brand_only = []

    for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
        data = json.load(open(fname, encoding='utf-8', errors='replace'))
        changed = False
        for m in data:
            brand = m.get('brand', '') or ''
            model = m.get('model', '') or ''
            sensor = m.get('sensor') or ''

            # Apply confirmed fixes
            for (b_key, m_key, old_s, new_s, note) in CONFIRMED_FIXES:
                if b_key and b_key.lower() not in brand.lower():
                    continue
                if m_key and m_key.lower() not in model.lower():
                    continue
                if sensor == old_s:
                    old = sensor
                    m['sensor'] = new_s
                    m['sensor_note'] = note
                    fixes_applied.append(f'{brand} {model}: {old} -> {new_s}')
                    changed = True

            # Apply invalid deletes
            for (b_key, m_key, old_s, reason) in INVALID_DELETE:
                if b_key and b_key.lower() not in brand.lower():
                    continue
                if m_key and m_key.lower() not in model.lower():
                    continue
                if sensor == old_s:
                    m['sensor'] = None
                    m['sensor_note'] = reason
                    deleted.append(f'{brand} {model}: {sensor} ({reason})')
                    changed = True

        if changed:
            json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        total += len(data)

    return total, fixes_applied, deleted

total, fixes, deletes = apply_fixes()

print(f'Processed {total} cameras')
print(f'\n=== 修正 applied ({len(fixes)}) ===')
for f in fixes:
    print(f'  {f}')
print(f'\n=== 剔除 deleted ({len(deletes)}) ===')
for d in deletes:
    print(f'  {d}')
