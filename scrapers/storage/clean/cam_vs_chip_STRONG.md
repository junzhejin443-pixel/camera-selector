# 相机 vs 芯片 强差异（疑似芯片标错）

规则: 同一型号上 **分辨率宽 + 像元** 同时与芯片库不符（或三字段皆不符）。
排除 Gpixel/Aptina 等厂商名占位。

共 **164** 台相机。

## 按品牌

- 海康机器人: 15
- 欧姆龙: 15
- Basler: 12
- ARTRAY: 11
- 大华/华睿: 10
- Baumer: 10
- Imaging Source: 10
- 深视智能: 9
- 凌云光: 8
- Photonfocus: 8
- 汇川: 6
- 图谱光电: 6
- CIS: 6
- OPT: 6
- BlueVision: 5
- 度申: 4
- IO Industries: 4
- 大恒图像: 3
- AVT: 3
- 千眼狼: 2
- IDS: 2
- Imperx: 2
- Lumenera: 2
- 微视: 2
- Vieworks: 1
- Andor: 1
- 博视像元: 1

## 按芯片 PN

- `PYTHON2000`: 25
- `IMX265`: 14
- `ISX017`: 13
- `IMX264`: 10
- `AR0234`: 10
- `IMX334`: 8
- `GSPRINT4521`: 8
- `IMX252`: 7
- `IMX411`: 6
- `IMX273`: 5
- `IMX183`: 4
- `MT9M031`: 4
- `AR0134`: 4
- `GMAX2424`: 4
- `GMAX2505`: 4
- `AR0521`: 3
- `XGS45000`: 3
- `IMX178`: 3
- `GSPRINT4510`: 3
- `MT9M131`: 2
- `IMX174`: 2
- `ICX674`: 2
- `IMX367`: 2
- `PYTHON`: 2
- `EV76C560`: 2
- `ICX445`: 2
- `IMX990`: 1
- `IMX287`: 1
- `GSPRINT5514BSI`: 1
- `GSENSE2020`: 1

## 明细

| 品牌 | 型号 | 标注芯片 | 相机 res | 芯片库 res | 相机 μm | 芯片 μm | 不符字段 |
|------|------|----------|----------|------------|---------|---------|----------|
| ARTRAY | ARTCAM-1400MI-USB3-T2 | MT9M131 | 4608x3288 | 1280x1024 | 1.4 | 3.6 | pixel_um,res_h,res_w |
| ARTRAY | ARTCAM-1400MI-WOM | MT9M131 | 4608x3288 | 1280x1024 | 1.4 | 3.6 | pixel_um,res_h,res_w |
| ARTRAY | ARTCAM-990SWIR-TEC | IMX990 | 5x5 | 1280x1024 | 20.3 | 5.0 | pixel_um,res_h,res_w |
| BlueVision | BVC8250GC | IMX273 | 2448x1840 | 1440x1080 | 2.74 | 3.45 | pixel_um,res_h,res_w |
| BlueVision | BVC8350GC | IMX273 | 2448x1840 | 1440x1080 | 2.74 | 3.45 | pixel_um,res_h,res_w |
| BlueVision | BVC8350LC | IMX273 | 2448x1840 | 1440x1080 | 2.74 | 3.45 | pixel_um,res_h,res_w |
| BlueVision | BVC8350LC-NIR | IMX273 | 2448x1840 | 1440x1080 | 2.74 | 3.45 | pixel_um,res_h,res_w |
| BlueVision | BVC8360GC | IMX273 | 2448x1840 | 1440x1080 | 2.74 | 3.45 | pixel_um,res_h,res_w |
| Vieworks | VQ-20MG2-M/C 6 H | IMX287 | 5472x3648 | 728x544 | 2.4 | 6.9 | pixel_um,res_h,res_w |
| 凌云光 | LB6000-CL151-05M-01 | IMX411 | 16384x9200 | 14192x10640 | 3.2 | 3.76 | pixel_um,res_h,res_w |
| 凌云光 | LB6000-CX151-16M | IMX411 | 16384x9200 | 14192x10640 | 3.2 | 3.76 | pixel_um,res_h,res_w |
| 凌云光 | LB6000-CX151-16M-00 | IMX411 | 16384x9200 | 14192x10640 | 3.2 | 3.76 | pixel_um,res_h,res_w |
| 凌云光 | LBAS-GE200E-5C | IMX183 | 5120x3840 | 5472x3648 | 1.4 | 2.4 | pixel_um,res_h,res_w |
| 凌云光 | LBAS-GE200E-5M | IMX183 | 5120x3840 | 5472x3648 | 1.4 | 2.4 | pixel_um,res_h,res_w |
| 千眼狼 | Qbit 4610 | GSPRINT5514BSI | 4096x2304 | 4608x3072 | 4.6 | 5.5 | pixel_um,res_h,res_w |
| 大华/华睿 | HR-SL2460MR-A1 | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 大华/华睿 | HR-SL2460MR-A2 | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 大恒图像 | ME2S-2560-15U3M | IMX264 | 5064x5064 | 2448x2048 | 2.5 | 3.45 | pixel_um,res_h,res_w |
| 度申 | M3ST630-H-O2C | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 度申 | M3ST630M-H-O2C | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 度申 | MGS630M-H2 | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 度申 | MGV160-H2 | IMX264 | 1480x1092 | 2448x2048 | 4.0 | 3.45 | pixel_um,res_h,res_w |
| 汇川 | IC0600GC | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 汇川 | IC0600GM | IMX252 | 3072x2048 | 2048x1536 | 2.4 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CM3040C-1H | IMX265 | 2560x1440 | 2048x1536 | 2.9 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CM3040C-1H(MSD) | IMX265 | 2560x1440 | 2048x1536 | 2.9 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CM3120C-1H | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CT120R-9GC01-BASE | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CT120R-9GC01-MAX | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CT120R-9GC01-PRO | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CT120R-9GM01-BASE | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CT120R-9GM01-MAX | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 海康机器人 | MV-CT120R-9GM01-PRO | IMX264 | 4096x3024 | 2448x2048 | 2.0 | 3.45 | pixel_um,res_h,res_w |
| 深视智能 | Solis B518 | GSENSE2020 | 800x600 | 2048x2040 | 18.0 | 6.5 | pixel_um,res_h,res_w |
| ARTRAY | ARTCAM-500MI-NIR-USB3-T2 | MT9M031 | 2592x1944 | 1280x960 | 2.2 | 3.75 | pixel_um,res_w |
| ARTRAY | ARTCAM-500MI-NIR-WOM | MT9M031 | 2560x1920 | 1280x960 | 2.2 | 3.75 | pixel_um,res_w |
| ARTRAY | ARTCAM-500MI-USB3-T2 | MT9M031 | 2592x1944 | 1280x960 | 2.2 | 3.75 | pixel_um,res_w |
| ARTRAY | ARTCAM-500MI-WOM | MT9M031 | 2592x1944 | 1280x960 | 2.2 | 3.75 | pixel_um,res_w |
| Andor | iXon Life 888 EMCCD | CCD97 | 1024x1024 | 512x512 | 888.0 | 16.0 | pixel_um,res_w |
| 图谱光电 | sCCD01AM | Teledyne e2v | 2048x1 | 832x600 | 15.0 | 10.0 | pixel_um,res_w |
| 大恒图像 | MER2-060-642U3M | IMX174 | 1024x600 | 1936x1216 | 8.0 | 5.86 | pixel_um,res_w |
| 大恒图像 | MER2-060-642U3M-L | IMX174 | 1024x600 | 1936x1216 | 8.0 | 5.86 | pixel_um,res_w |
| ARTRAY | ARTCAM-130MWIR | AR0134 | 1280x1024 | 1280x960 | 10.0 | 3.75 | pixel_um,res_h |
| ARTRAY | ARTCAM-130SWIR-CL | AR0134 | 1280x1024 | 1280x960 | 10.0 | 3.75 | pixel_um,res_h |
| ARTRAY | ARTCAM-130SWIR-USB3 | AR0134 | 1280x1024 | 1280x960 | 10.0 | 3.75 | pixel_um,res_h |
| ARTRAY | ARTCAM-9701UV | AR0134 | 1280x1024 | 1280x960 | 9.76 | 3.75 | pixel_um,res_h |
| AVT | Alvium 1500 C-210 | AR0521 | 1928x1088 | 2592x1944 | 2.2 | 2.2 | res_h,res_w |
| AVT | Alvium FP3-210 | AR0521 | 1928x1088 | 2592x1944 | 2.2 | 2.2 | res_h,res_w |
| AVT | Alvium GM2-210 | AR0521 | 1928x1088 | 2592x1944 | 2.2 | 2.2 | res_h,res_w |
| Basler | a2A2590-22gcBAS | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-22gcPRO | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-22gmBAS | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-22gmPRO | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-60ucBAS | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-60ucPRO | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-60umBAS | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | a2A2590-60umPRO | IMX334 | 2612x1960 | 3840x2160 | 2.0 | 2.0 | res_h,res_w |
| Basler | acA1920-150uc | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Basler | acA1920-150um | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Basler | acA1920-48gc | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Basler | acA1920-48gm | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXG-25C | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXG-25C.I | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXG-25C.I.XT | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXG-25M | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXG-25M.I | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXG-25M.I.XT | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXU-25C | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VCXU-25M | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VEXG-25C | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| Baumer | VEXG-25M | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| CIS | VCC-120CXP1M | ICX674 | 13264x9180 | 1936x1458 | 2.2 | 4.54 | res_h,res_w |
| CIS | VCC-120CXP1R | ICX674 | 13264x9180 | 1936x1458 | 2.2 | 4.54 | res_h,res_w |
| CIS | VCC-2CXP2M | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| CIS | VCC-8K1 | XGS45000 | 7680x4320 | 8192x5460 | 3.2 | 3.2 | res_h,res_w |
| CIS | VCC-8K1-EF | XGS45000 | 7680x4320 | 8192x5460 | 3.2 | 3.2 | res_h,res_w |
| CIS | VCC-8K1-PL | XGS45000 | 7680x4320 | 8192x5460 | 3.2 | 3.2 | res_h,res_w |
| IDS | UI-3160CP-C | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| IDS | UI-3160CP-M | PYTHON2000 | 1984x1264 | 1920x1200 | 4.8 | 4.8 | res_h,res_w |
| IO Industries | 2KSDI-Mini RS | IMX183 | 2048x1080 | 5472x3648 | None | 2.4 | res_h,res_w |
| IO Industries | 4KSDI-Mini RS | IMX183 | 4096x2160 | 5472x3648 | None | 2.4 | res_h,res_w |
| IO Industries | Redwood 5MP CQ | GSPRINT4521 | 2560x2016 | 5120x4096 | None | 4.5 | res_h,res_w |
| IO Industries | Redwood 5MP CX | GSPRINT4521 | 2560x2016 | 5120x4096 | None | 4.5 | res_h,res_w |
| Imaging Source | DFK 32AUVR024 | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DFK 32BUVR024 | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DFM 32UVR024-ML | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DFM 32UVR024-MLA | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DFM 32UVR024-MLPB | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DMK 32AUVR024 | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DMK 32BUVR024 | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DMM 32UVR024-ML | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DMM 32UVR024-MLA | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imaging Source | DMM 32UVR024-MLPB | AR0234 | 744x480 | 1920x1200 | 6.0 | 3.0 | res_h,res_w |
| Imperx | SDI-C2010C | IMX265 | 1920x1080 | 2048x1536 | None | 3.45 | res_h,res_w |
| Imperx | SDI-C2010M | IMX265 | 1920x1080 | 2048x1536 | None | 3.45 | res_h,res_w |
| Lumenera | LT-C4430 | IMX367 | 5472x3672 | 4432x4436 | 3.45 | 3.45 | res_h,res_w |
| Lumenera | LT-M4430 | IMX367 | 5472x3672 | 4432x4436 | 3.45 | 3.45 | res_h,res_w |
| OPT | OPT-CC1-C060-GR1-00 | IMX265 | 3072x2048 | 2048x1536 | None | 3.45 | res_h,res_w |
| OPT | OPT-CC1-C060-UR1-10 | IMX265 | 3072x2048 | 2048x1536 | None | 3.45 | res_h,res_w |
| OPT | OPT-CC1-M060-GR1-10 | IMX265 | 3072x2048 | 2048x1536 | None | 3.45 | res_h,res_w |
| OPT | OPT-CC1-M060-UR1-10 | IMX265 | 3072x2048 | 2048x1536 | None | 3.45 | res_h,res_w |
| OPT | OPT-CH1-M1000-XGG3-02 | IMX461 | 11264x9200 | 11648x8742 | None | 3.76 | res_h,res_w |
| OPT | OPT-CH1-M1500-XGG3-02 | IMX411 | 16544x9200 | 14192x10640 | None | 3.76 | res_h,res_w |
| Photonfocus | MV0-D1984-O01-3D06-G2 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | MV0-D1984-O01-G2 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | MV2-D1984-O01-3D06-G1 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | MV2-D1984-O01-G1 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | OEM0-D1984-O01-3D06-G2 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | OEM0-D1984-O01-G2 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | OEM2-D1984-O01-3D06-G1 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| Photonfocus | OEM2-D1984-O01-G1 | PYTHON2000 | 1984x1264 | 1920x1200 | None | 4.8 | res_h,res_w |
| 凌云光 | SH6-207 | IMX265 | 2048x1024 | 2048x1536 | 9.0 | 3.45 | pixel_um,res_h |
| 凌云光 | SH6-802 | IMX304 | 4096x2047 | 4096x3000 | 4.5 | 3.45 | pixel_um,res_h |
| 凌云光 | SHS-101 | PYTHON1300 | 1280x864 | 1280x1024 | 10.0 | 4.8 | pixel_um,res_h |
| 千眼狼 | G536M/C_Pro | GSPRINT4521 | 2560x2016 | 5120x4096 | None | 4.5 | res_h,res_w |
| 博视像元 | BC-SC5M6X1-AN | IMX250 | 2048x2448 | 2464x2056 | 3.45 | 3.45 | res_h,res_w |
| 图谱光电 | IUD16000KMA | PYTHON | 4096x4096 | 808x608 | 4.5 | 4.8 | res_h,res_w |
| 图谱光电 | IUD25000KMA | PYTHON | 5120x5120 | 808x608 | 4.5 | 4.8 | res_h,res_w |
| 图谱光电 | WECAM5MPA | IMX178 | 2592x1944 | 3088x2064 | 2.4 | 2.4 | res_h,res_w |
| 图谱光电 | XCAM1080PHB | IMX178 | 2592x1944 | 3088x2064 | 2.4 | 2.4 | res_h,res_w |
| 图谱光电 | XFCAM1080PHB | IMX178 | 2592x1944 | 3088x2064 | 2.4 | 2.4 | res_h,res_w |
| 大华/华睿 | AE5207CG010 | IMX265 | 2048x1200 | 2048x1536 | 4.0 | 3.45 | pixel_um,res_h |
| 大华/华睿 | AE5207CG010-NOPOE | IMX265 | 2048x1200 | 2048x1536 | 4.0 | 3.45 | pixel_um,res_h |
| 大华/华睿 | AE5207MG010 | IMX265 | 2048x1200 | 2048x1536 | 4.0 | 3.45 | pixel_um,res_h |
| 大华/华睿 | AE5207MG010-NOPOE | IMX265 | 2048x1200 | 2048x1536 | 4.0 | 3.45 | pixel_um,res_h |
| 大华/华睿 | AH3B47CG000 | GMAX2424 | 6016x4096 | 5472x3648 | 2.4 | 2.4 | res_h,res_w |
| 大华/华睿 | AH3B47CU000 | GMAX2424 | 6016x4096 | 5472x3648 | 2.4 | 2.4 | res_h,res_w |
| 大华/华睿 | AH3B47MG000 | GMAX2424 | 6016x4096 | 5472x3648 | 2.4 | 2.4 | res_h,res_w |
| 大华/华睿 | AH3B47MU000 | GMAX2424 | 6016x4096 | 5472x3648 | 2.4 | 2.4 | res_h,res_w |
| 微视 | RS-A363-GC150 | EV76C560 | 752x480 | 1280x1024 | 5.3 | 5.3 | res_h,res_w |
| 微视 | RS-A363-GM150 | EV76C560 | 752x480 | 1280x1024 | 5.3 | 5.3 | res_h,res_w |
| 欧姆龙 | STC-S133P | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-ACS | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-AL | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-CS | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-I | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-IACS | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-IAL | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-ICS | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-IL | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-ILS | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-L | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-LS | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-S133P-NF | ISX017 | 1211x576 | 1280x720 | 3.5 | 3.5 | res_h,res_w |
| 欧姆龙 | STC-SB133POEHS | ICX445 | 1360x1050 | 1292x964 | 3.75 | 3.75 | res_h,res_w |
| 欧姆龙 | STC-SC133POEHS | ICX445 | 1360x1050 | 1292x964 | 3.75 | 3.75 | res_h,res_w |
| 汇川 | INV6464-4gc | IMX264 | 6464x4852 | 2448x2048 | None | 3.45 | res_h,res_w |
| 汇川 | INV6464-4gm | IMX265 | 6464x4852 | 2048x1536 | None | 3.45 | res_h,res_w |
| 汇川 | INV9344-17gm | IMX411 | 9344x7000 | 14192x10640 | None | 3.76 | res_h,res_w |
| 汇川 | INV9344-2gm | IMX411 | 9344x7000 | 14192x10640 | None | 3.76 | res_h,res_w |
| 海康机器人 | MV-CH250-60GC | GMAX2505 | 5120x5120 | 2600x2160 | 2.5 | 2.5 | res_h,res_w |
| 海康机器人 | MV-CH250-60GM | GMAX2505 | 5120x5120 | 2600x2160 | 2.5 | 2.5 | res_h,res_w |
| 海康机器人 | MV-CH250-60UC | GMAX2505 | 5120x5120 | 2600x2160 | 2.5 | 2.5 | res_h,res_w |
| 海康机器人 | MV-CH250-60UM | GMAX2505 | 5120x5120 | 2600x2160 | 2.5 | 2.5 | res_h,res_w |
| 海康机器人 | MV-CM2020C-0H | IMX249 | 1920x1080 | 1936x1216 | 3.75 | 5.86 | pixel_um,res_h |
| 海康机器人 | MV-CS013-60GN | IMX297 | 1224x1024 | 750x540 | 6.9 | 6.9 | res_h,res_w |
| 深视智能 | SH3-502 | GSPRINT4521 | 2560x1920 | 5120x4096 | None | 4.5 | res_h,res_w |
| 深视智能 | SH6-201 | GSPRINT4510 | 2048x1024 | 4608x2176 | 9.0 | 4.5 | res_h,res_w |
| 深视智能 | SH6-204 | GSPRINT4510 | 2048x1024 | 4608x2176 | 9.0 | 4.5 | res_h,res_w |
| 深视智能 | SH6-207 | GSPRINT4510 | 2048x1024 | 4608x2176 | 9.0 | 4.5 | res_h,res_w |
| 深视智能 | SH6-502S | GSPRINT4521 | 2560x1920 | 5120x4096 | None | 4.5 | res_h,res_w |
| 深视智能 | SH6-503S | GSPRINT4521 | 2560x1920 | 5120x4096 | None | 4.5 | res_h,res_w |
| 深视智能 | SH6-504 | GSPRINT4521 | 2560x2016 | 5120x4096 | None | 4.5 | res_h,res_w |
| 深视智能 | SH6-505 | GSPRINT4521 | 2560x2016 | 5120x4096 | None | 4.5 | res_h,res_w |