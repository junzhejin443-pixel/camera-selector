# 相机参数 vs 芯片库参数 差异报告

生成自 `ALL_cameras_list.json` + `sensor_library` / 各品牌 sensors / Gpixel线阵库

## 汇总

| 项 | 数量 |
|----|------|
| cameras_total | 10472 |
| no_sensor | 156 |
| invalid_sensor_name | 307 |
| chip_not_in_library | 1147 |
| cameras_matched_to_chip | 8862 |
| param_mismatches | 1035 |
| high | 671 |
| medium | 337 |
| low | 27 |
| chips_indexed | 411 |

## 非法芯片名（品牌占位，非 PN）

- `Teledyne DALSA`: **163** 台
- `定制`: **139** 台
- `Sony ICX`: **5** 台

## 高严重度参数不符 TOP 芯片

- `PYTHON2000`: 50 条
- `Gpixel`: 44 条
- `ISX017`: 43 条
- `IMX264`: 39 条
- `IMX265`: 31 条
- `IMX430`: 26 条
- `IMX252`: 25 条
- `IMX304`: 22 条
- `IMX411`: 21 条
- `AR0234`: 20 条
- `PYTHON1300`: 19 条
- `AR0134`: 18 条
- `GSPRINT4521`: 18 条
- `IMX334`: 16 条
- `IMX273`: 16 条
- `GSPRINT4510`: 15 条
- `Teledyne e2v CCD`: 14 条
- `IMX253`: 13 条
- `IMX172`: 12 条
- `IMX183`: 11 条
- `GL3504`: 9 条
- `MT9M031`: 8 条
- `GMAX2424`: 8 条
- `AR0135`: 8 条
- `GMAX2505`: 8 条

## 高严重度 TOP 品牌

- 海康机器人: 107
- 欧姆龙: 48
- 图谱光电: 43
- 凌云光: 34
- 迈德威视: 32
- DALSA: 31
- ARTRAY: 30
- 大华/华睿: 29
- 深视智能: 25
- Basler: 24
- Baumer: 20
- Imaging Source: 20
- OPT: 18
- 度申: 18
- 微视: 17
- BlueVision: 16
- Photonfocus: 16
- 汇川: 14
- CIS: 13
- PI: 13

## 高严重度样例（最多 80 条）

| 品牌 | 型号 | 芯片 | 字段 | 相机 | 芯片库 | 说明 |
|------|------|------|------|------|--------|------|
| ARTRAY | ARTCAM-022MINI | MT9V022 | res_w | 640.0 | 752.0 | 水平分辨率不符: 相机640.0 vs 芯片752.0 |
| ARTRAY | ARTCAM-130HP-WOM | AR0134 | res_h | 1024.0 | 960.0 | 垂直分辨率不符: 相机1024.0 vs 芯片960.0 |
| ARTRAY | ARTCAM-130MWIR | AR0134 | res_h | 1024.0 | 960.0 | 垂直分辨率不符: 相机1024.0 vs 芯片960.0 |
| ARTRAY | ARTCAM-130MWIR | AR0134 | pixel_um | 10.0 | 3.75 | 像元尺寸不符: 相机10.0μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-130SWIR-CL | AR0134 | res_h | 1024.0 | 960.0 | 垂直分辨率不符: 相机1024.0 vs 芯片960.0 |
| ARTRAY | ARTCAM-130SWIR-CL | AR0134 | pixel_um | 10.0 | 3.75 | 像元尺寸不符: 相机10.0μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-130SWIR-USB3 | AR0134 | res_h | 1024.0 | 960.0 | 垂直分辨率不符: 相机1024.0 vs 芯片960.0 |
| ARTRAY | ARTCAM-130SWIR-USB3 | AR0134 | pixel_um | 10.0 | 3.75 | 像元尺寸不符: 相机10.0μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-1400MI-USB3-T2 | MT9M131 | res_w | 4608.0 | 1280.0 | 水平分辨率不符: 相机4608.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-1400MI-USB3-T2 | MT9M131 | res_h | 3288.0 | 1024.0 | 垂直分辨率不符: 相机3288.0 vs 芯片1024.0 |
| ARTRAY | ARTCAM-1400MI-USB3-T2 | MT9M131 | pixel_um | 1.4 | 3.6 | 像元尺寸不符: 相机1.4μm vs 芯片3.6μm |
| ARTRAY | ARTCAM-1400MI-WOM | MT9M131 | res_w | 4608.0 | 1280.0 | 水平分辨率不符: 相机4608.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-1400MI-WOM | MT9M131 | res_h | 3288.0 | 1024.0 | 垂直分辨率不符: 相机3288.0 vs 芯片1024.0 |
| ARTRAY | ARTCAM-1400MI-WOM | MT9M131 | pixel_um | 1.4 | 3.6 | 像元尺寸不符: 相机1.4μm vs 芯片3.6μm |
| ARTRAY | ARTCAM-500MI-NIR-USB3-T2 | MT9M031 | res_w | 2592.0 | 1280.0 | 水平分辨率不符: 相机2592.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-500MI-NIR-USB3-T2 | MT9M031 | pixel_um | 2.2 | 3.75 | 像元尺寸不符: 相机2.2μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-500MI-NIR-WOM | MT9M031 | res_w | 2560.0 | 1280.0 | 水平分辨率不符: 相机2560.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-500MI-NIR-WOM | MT9M031 | pixel_um | 2.2 | 3.75 | 像元尺寸不符: 相机2.2μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-500MI-USB3-T2 | MT9M031 | res_w | 2592.0 | 1280.0 | 水平分辨率不符: 相机2592.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-500MI-USB3-T2 | MT9M031 | pixel_um | 2.2 | 3.75 | 像元尺寸不符: 相机2.2μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-500MI-WOM | MT9M031 | res_w | 2592.0 | 1280.0 | 水平分辨率不符: 相机2592.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-500MI-WOM | MT9M031 | pixel_um | 2.2 | 3.75 | 像元尺寸不符: 相机2.2μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-9701-USB3 | Gpixel | res_w | 1280.0 | 5120.0 | 水平分辨率不符: 相机1280.0 vs 芯片5120.0 |
| ARTRAY | ARTCAM-9701-USB3 | Gpixel | res_h | 1024.0 | 5120.0 | 垂直分辨率不符: 相机1024.0 vs 芯片5120.0 |
| ARTRAY | ARTCAM-9701-USB3 | Gpixel | pixel_um | 9.76 | 2.5 | 像元尺寸不符: 相机9.76μm vs 芯片2.5μm |
| ARTRAY | ARTCAM-9701UV | AR0134 | res_h | 1024.0 | 960.0 | 垂直分辨率不符: 相机1024.0 vs 芯片960.0 |
| ARTRAY | ARTCAM-9701UV | AR0134 | pixel_um | 9.76 | 3.75 | 像元尺寸不符: 相机9.76μm vs 芯片3.75μm |
| ARTRAY | ARTCAM-990SWIR-TEC | IMX990 | res_w | 5.0 | 1280.0 | 水平分辨率不符: 相机5.0 vs 芯片1280.0 |
| ARTRAY | ARTCAM-990SWIR-TEC | IMX990 | res_h | 5.0 | 1024.0 | 垂直分辨率不符: 相机5.0 vs 芯片1024.0 |
| ARTRAY | ARTCAM-990SWIR-TEC | IMX990 | pixel_um | 20.3 | 5.0 | 像元尺寸不符: 相机20.3μm vs 芯片5.0μm |
| AVT | Alvium 1500 C-210 | AR0521 | res_w | 1928.0 | 2592.0 | 水平分辨率不符: 相机1928.0 vs 芯片2592.0 |
| AVT | Alvium 1500 C-210 | AR0521 | res_h | 1088.0 | 1944.0 | 垂直分辨率不符: 相机1088.0 vs 芯片1944.0 |
| AVT | Alvium FP3-210 | AR0521 | res_w | 1928.0 | 2592.0 | 水平分辨率不符: 相机1928.0 vs 芯片2592.0 |
| AVT | Alvium FP3-210 | AR0521 | res_h | 1088.0 | 1944.0 | 垂直分辨率不符: 相机1088.0 vs 芯片1944.0 |
| AVT | Alvium GM2-210 | AR0521 | res_w | 1928.0 | 2592.0 | 水平分辨率不符: 相机1928.0 vs 芯片2592.0 |
| AVT | Alvium GM2-210 | AR0521 | res_h | 1088.0 | 1944.0 | 垂直分辨率不符: 相机1088.0 vs 芯片1944.0 |
| AVT | hr49CCL | GMAX3265 | res_w | 7008.0 | 9344.0 | 水平分辨率不符: 相机7008.0 vs 芯片9344.0 |
| AVT | hr49CCX12 | GMAX3265 | res_w | 7008.0 | 9344.0 | 水平分辨率不符: 相机7008.0 vs 芯片9344.0 |
| AVT | hr49MCL | GMAX3265 | res_w | 7008.0 | 9344.0 | 水平分辨率不符: 相机7008.0 vs 芯片9344.0 |
| AVT | hr49MCX12 | GMAX3265 | res_w | 7008.0 | 9344.0 | 水平分辨率不符: 相机7008.0 vs 芯片9344.0 |
| Basler | a2A2590-22gcBAS | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-22gcBAS | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-22gcPRO | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-22gcPRO | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-22gmBAS | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-22gmBAS | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-22gmPRO | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-22gmPRO | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-60ucBAS | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-60ucBAS | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-60ucPRO | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-60ucPRO | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-60umBAS | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-60umBAS | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | a2A2590-60umPRO | IMX334 | res_w | 2612.0 | 3840.0 | 水平分辨率不符: 相机2612.0 vs 芯片3840.0 |
| Basler | a2A2590-60umPRO | IMX334 | res_h | 1960.0 | 2160.0 | 垂直分辨率不符: 相机1960.0 vs 芯片2160.0 |
| Basler | acA1920-150uc | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Basler | acA1920-150uc | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Basler | acA1920-150um | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Basler | acA1920-150um | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Basler | acA1920-48gc | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Basler | acA1920-48gc | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Basler | acA1920-48gm | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Basler | acA1920-48gm | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXG-25C | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXG-25C | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXG-25C.I | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXG-25C.I | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXG-25C.I.XT | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXG-25C.I.XT | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXG-25M | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXG-25M | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXG-25M.I | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXG-25M.I | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXG-25M.I.XT | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXG-25M.I.XT | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXU-25C | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXU-25C | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |
| Baumer | VCXU-25M | PYTHON2000 | res_w | 1984.0 | 1920.0 | 水平分辨率不符: 相机1984.0 vs 芯片1920.0 |
| Baumer | VCXU-25M | PYTHON2000 | res_h | 1264.0 | 1200.0 | 垂直分辨率不符: 相机1264.0 vs 芯片1200.0 |

## 芯片库缺失 PN（出现最多）

- `G12242-0707W`: 143 台相机引用但库中无参数
- `LineScan`: 42 台相机引用但库中无参数
- `AR02020`: 41 台相机引用但库中无参数
- `Vieworks Hybrid TDI`: 38 台相机引用但库中无参数
- `Intensified CCD`: 30 台相机引用但库中无参数
- `IMX678`: 28 台相机引用但库中无参数
- `KLI2113`: 28 台相机引用但库中无参数
- `NED`: 23 台相机引用但库中无参数
- `LUPA13002`: 21 台相机引用但库中无参数
- `CMV71`: 21 台相机引用但库中无参数
- `Hamamatsu`: 19 台相机引用但库中无参数
- `DR2K7`: 18 台相机引用但库中无参数
- `IMX415`: 17 台相机引用但库中无参数
- `GSPRINT4501`: 14 台相机引用但库中无参数
- `GL5008`: 14 台相机引用但库中无参数
- `IMX307`: 14 台相机引用但库中无参数
- `IMX577`: 14 台相机引用但库中无参数
- `GLT5009`: 13 台相机引用但库中无参数
- `VOx`: 12 台相机引用但库中无参数
- `AR01820`: 12 台相机引用但库中无参数
- `Aptina`: 12 台相机引用但库中无参数
- `EV2S8K`: 11 台相机引用但库中无参数
- `MT9M114`: 10 台相机引用但库中无参数
- `OG`: 10 台相机引用但库中无参数
- `IMX206`: 10 台相机引用但库中无参数
- `KLI10203`: 10 台相机引用但库中无参数
- `Special`: 10 台相机引用但库中无参数
- `Sharp E2525A`: 9 台相机引用但库中无参数
- `Forza`: 9 台相机引用但库中无参数
- `VR 1MP BSI CMOS`: 9 台相机引用但库中无参数

完整 JSON: `cam_vs_chip_mismatches.json`  
CSV: `cam_vs_chip_mismatches.csv`
