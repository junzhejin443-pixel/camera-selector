import json, glob, sys
sys.stdout.reconfigure(encoding='utf-8')

fixes = {
    # sensor_upper: (sensor_manufacturer, chip_vendor_guess, sensor_type, disclosure_level)
    'ISX017': ('Vieworks', 'Vieworks', 'CMOS', 'public'),
    'ISG1307': ('Vieworks', 'Vieworks', 'CMOS', 'public'),
    'ISG4006': ('Vieworks', 'Vieworks', 'CMOS', 'public'),
    'VIEWORKS HYBRID TDI': ('Vieworks', 'Vieworks', 'TDI CMOS', 'scientific'),
    'VIEWORKS': ('Vieworks', 'Vieworks', 'CMOS', 'public'),
    'INTENSIFIED CCD': ('Hamamatsu', 'Hamamatsu', 'Intensified CCD', 'scientific'),
    'NED': ('NED', 'NED', 'CMOS', 'public'),
    'OG': ('OmniVision', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'SHARP E2525A': ('Sharp', 'Sharp', 'CMOS', 'public'),
    'FORZA': ('Vision Research', 'Vision Research', 'Custom CMOS', 'proprietary'),
    'VR 1MP BSI CMOS': ('Vision Research', 'Vision Research', 'Custom CMOS', 'proprietary'),
    'VR 9.4MP CUSTOM CMOS': ('Vision Research', 'Vision Research', 'Custom CMOS', 'proprietary'),
    'VR 1MP FSI CMOS': ('Vision Research', 'Vision Research', 'Custom CMOS', 'proprietary'),
    'VR 1.2MP FSI CMOS': ('Vision Research', 'Vision Research', 'Custom CMOS', 'proprietary'),
    'VR 1.3MP CUSTOM CMOS': ('Vision Research', 'Vision Research', 'Custom CMOS', 'proprietary'),
    'EMCCD': ('Teledyne e2v', 'E2V', 'EMCCD', 'scientific'),
    'CCD20120': ('Teledyne e2v', 'E2V', 'EMCCD', 'scientific'),
    'CCD4240': ('Teledyne e2v', 'E2V', 'CCD', 'scientific'),
    'CCD97': ('Teledyne e2v', 'E2V', 'EMCCD', 'scientific'),
    'CCD4710': ('Teledyne e2v', 'E2V', 'CCD', 'scientific'),
    'CCD201': ('Teledyne e2v', 'E2V', 'EMCCD', 'scientific'),
    'CCD': ('Teledyne e2v', 'E2V', 'CCD', 'scientific'),
    'PIXELPLUS': ('Pixelplus', 'Pixelplus', 'CMOS', 'consumer_downgrade'),
    'TELI': ('TELI', 'TELI', 'CCD', 'scientific'),
    'EMERALD': ('Teledyne e2v', 'E2V', 'CMOS', 'scientific'),
    'SNAKE': ('Photonfocus', 'Photonfocus', 'CMOS', 'public'),
    'SC235': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC2110': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC130GS': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC5235S': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC5033': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC1235': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC2332': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SCG': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SMARTSENS (型号待确认)': ('SmartSens', 'SmartSens', 'CMOS', 'unknown'),
    'SMARTSENS SC410GS': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SMARTSENS SC3233': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'SC4236': ('SmartSens', 'SmartSens', 'CMOS', 'public'),
    'OV5640': ('OmniVision', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'OV4689': ('OmniVision', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'OV9732': ('OmniVision', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'OV2710': ('OmniVision', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'OS04A10': ('OmniVision', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'PIXART': ('Pixart', 'Pixart', 'CMOS', 'public'),
    'MICRON MV13': ('Micron (ON Semi)', 'onsemi', 'CMOS', 'public'),
    'BF3A03': ('OmniVision/Sharp', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'GC0308': ('OmniVision/Sharp', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'PAS5130': ('OmniVision/Sharp', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'MI2010': ('OmniVision/Sharp', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'PS5230': ('OmniVision/Sharp', 'OmniVision', 'CMOS', 'consumer_downgrade'),
    'ILX511': ('Sony', 'Sony', 'CCD', 'public'),
    'ILX554': ('Sony', 'Sony', 'CCD', 'public'),
    'TCD1304': ('Sony', 'Sony', 'CCD', 'public'),
    'VPS2163A': ('Vision Components', 'Vision Components', 'CMOS', 'proprietary'),
    'SCD CARDINAL 1280': ('SCD', 'SCD', 'InGaAs', 'scientific'),
    '定制': ('', '', '', 'unknown'),
    'CMOS': ('', '', '', 'unknown'),
    'MISC CMOS': ('', '', '', 'unknown'),
    'SCMOS': ('', '', '', 'unknown'),
    'SPECIAL': ('', '', '', 'unknown'),
}

total = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    if 'sensor_library' in fname or 'ALL_' in fname:
        continue
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    changed = False
    for m in data:
        s_upper = (m.get('sensor') or '').upper()
        if s_upper in fixes:
            manuf, vguess, dtype, dlevel = fixes[s_upper]
            if manuf: m['sensor_manufacturer'] = manuf
            if vguess: m['chip_vendor_guess'] = vguess
            if dtype: m['sensor_type'] = dtype
            if dlevel: m['disclosure_level'] = dlevel
            total += 1
            changed = True
    if changed:
        json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

print('批量更新完成:', total, '条')
