import json, glob, sys
sys.stdout.reconfigure(encoding='utf-8')

# 规范化映射表：当前值 → 规范分类
INTERFACE_MAP = {
    # Ethernet / GigE Vision
    'GigE':                             'GigE Vision',
    'GigE Vision':                       'GigE Vision',
    'GigE':                             'GigE Vision',
    '10GigE':                           '10GigE',
    '10GigE-Fiber':                     '10GigE',
    '20GigE':                           '20GigE',
    '50GigE':                           '50GigE',
    '100GigE':                          '100GigE',
    'QSFP28':                           'QSFP28',
    'QSFP+ / QSFP28':                   'QSFP28',
    '25GigE':                           '25GigE',

    # CoaXPress
    'CXP':                              'CXP-6',
    'CXP6':                             'CXP-6',
    'CXP12':                            'CXP-12',
    'CXP-3':                            'CXP-3',
    'CXP-Fiber':                        'CXP Fiber',
    'CXP-3':                            'CXP-3',

    # USB
    'USB3':                             'USB3 Vision',
    'USB3 Vision':                      'USB3 Vision',
    'USB2':                             'USB2',
    'USB10':                            'USB2',
    'USB5':                             'USB3 Vision',
    'USB3.2':                           'USB3 Vision',
    'UVC':                              'UVC',
    'USB':                              'USB3 Vision',
    'USB-C':                            'USB-C',
    'USB-C Wi-Fi 802.11ac':             'USB-C',
    'USB/Streaming':                    'USB3 Vision',
    'Streaming':                        'USB3 Vision',

    # Fiber
    'Fiber-2LC':                        'Fiber (LC)',
    'Fiber-LC':                         'Fiber (LC)',
    '2LC光纤接口':                       'Fiber (LC)',

    # CSI-2 / MIPI / FPC / Embedded
    'CSI-2':                            'CSI-2 (MIPI)',
    'MIPI':                             'CSI-2 (MIPI)',
    'MIPI D-PHY CSI-2 1Ch 4Lane':      'CSI-2 (MIPI)',
    'BCON_MIPI':                        'CSI-2 (MIPI)',
    'FPC':                              'FPC (Embedded)',
    'FPD-Link III':                     'FPD-Link III',
    'FPD-Link':                         'FPD-Link III',

    # Video
    'HDMI':                             'HDMI',
    'HDMI (RGB 8bits 4:4:4)':           'HDMI',
    'SDI':                              'SDI',
    'HD-SDI':                           'HD-SDI',
    '3G-SDI 4:2:2 YCrCb 10bits':       '3G-SDI',
    'HD-SDI (SMPTE292M) YPbPr':        'HD-SDI',
    'CVBS(PAL-N制式)':                  'CVBS',

    # Analog
    'Analog':                           'Analog',
    'Analog Progressive':               'Analog',

    # GMSL / Serdes
    'GMSL2':                            'GMSL2',
    'Opt-C:Link':                       'GMSL2',

    # PCIe
    'PCIe':                             'PCIe',

    # Internal / System
    'LEMO':                             'Internal (LEMO)',
    '内录/LEMO':                         'Internal (LEMO)',
    '内录/USB-C':                        'Internal (USB-C)',
    'Sync':                             'Internal (Sync)',
    '主机同步':                          'Internal (Sync)',
    '主机同步(多头)':                     'Internal (Sync)',
    'RT/Thunderbolt/系统':               'Thunderbolt',
    '系统':                              'System',
    '系统主机':                           'System',

    # Wireless
    'Wi-Fi 802.11n':                   'Wi-Fi',
    'Wi-Fi USB':                        'Wi-Fi',
    'USB-C Wi-Fi 802.11ac':             'Wi-Fi',
    'LAN Wi-Fi 802.11ac':              'Wi-Fi',
    'Type-C Monitor USB Video WiFi':   'Wi-Fi',

    # Storage
    'CFast':                            'CFast',

    # CoF
    'CoF':                              'CoF',
    'COF':                              'CoF',

    # 其他
    'GVIF':                             'GVIF (Sony)',
    'DVI 1.0 (RGB)':                    'DVI',
    'LVCMOS':                           'LVCMOS',
    'Embedded':                         'Embedded',
}

changes = 0
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    if 'sensor_library' in fname or 'ALL_' in fname:
        continue
    data = json.load(open(fname, encoding='utf-8', errors='replace'))
    changed = False
    for m in data:
        iface = m.get('interface') or ''
        if not iface:
            continue
        # 先精确匹配，再模糊匹配
        new_iface = None
        if iface in INTERFACE_MAP:
            new_iface = INTERFACE_MAP[iface]
        else:
            # 模糊匹配
            iu = iface.upper()
            if 'GIGE' in iu or 'GIG E' in iu: new_iface = 'GigE Vision'
            elif '10GIG' in iu or '10 GIG' in iu: new_iface = '10GigE'
            elif '20GIG' in iu or '20 GIG' in iu: new_iface = '20GigE'
            elif '50GIG' in iu or '50 GIG' in iu: new_iface = '50GigE'
            elif 'CXP' in iu: new_iface = 'CXP-6'
            elif 'USB3' in iu or 'USB 3' in iu: new_iface = 'USB3 Vision'
            elif 'USB2' in iu or 'USB 2' in iu: new_iface = 'USB2'
            elif 'USB' in iu: new_iface = 'USB3 Vision'
            elif 'UVC' in iu: new_iface = 'UVC'
            elif 'CSI' in iu or 'MIPI' in iu: new_iface = 'CSI-2 (MIPI)'
            elif 'FPC' in iu: new_iface = 'FPC (Embedded)'
            elif 'HDMI' in iu: new_iface = 'HDMI'
            elif 'SDI' in iu: new_iface = 'SDI'
            elif 'CVBS' in iu: new_iface = 'CVBS'
            elif 'FIBER' in iu or 'LC' in iu: new_iface = 'Fiber (LC)'
            elif 'QSFP' in iu: new_iface = 'QSFP28'
            elif 'GMSL' in iu: new_iface = 'GMSL2'
            elif 'LEMO' in iu: new_iface = 'Internal (LEMO)'
            elif 'SYNC' in iu or '同步' in iface: new_iface = 'Internal (Sync)'
            elif 'THUNDER' in iu or '雷电' in iface: new_iface = 'Thunderbolt'
            elif 'PCIE' in iu or 'PCI' in iu: new_iface = 'PCIe'
            elif 'SYSTEM' in iu or '系统' in iface: new_iface = 'System'
            elif 'WIFI' in iu or 'WI-FI' in iu: new_iface = 'Wi-Fi'
            elif 'ANALOG' in iu: new_iface = 'Analog'
            elif 'COF' in iu: new_iface = 'CoF'
            elif 'CFAST' in iu: new_iface = 'CFast'

        if new_iface and new_iface != iface:
            m['interface'] = new_iface
            changes += 1
            changed = True
    if changed:
        json.dump(data, open(fname, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

print('接口规范化完成:', changes, '条')

# 统计规范化后的分布
from collections import Counter
iface_new = Counter()
for fname in glob.glob('scrapers/storage/clean/*_cameras.json'):
    if 'sensor_library' in fname or 'ALL_' in fname: continue
    for m in json.load(open(fname, encoding='utf-8', errors='replace')):
        i = m.get('interface') or ''
        if i: iface_new[i] += 1

print('\n规范化后接口分布 (共{}种):'.format(len(iface_new)))
for i, c in sorted(iface_new.items(), key=lambda x: -x[1]):
    print('  {:30} {:>5}'.format(i, c))
