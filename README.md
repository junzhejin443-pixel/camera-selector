# 工业相机选型工具 (camera-selector)

多品牌工业相机目录 + 本地网页选型 UI（面阵 / 线阵·TDI / 高速 / 科学 / 显微等）。  
数据来自各厂商公开规格页抓取与清洗，**仅供选型参考，不构成商务报价依据**。

## 别人怎么用（GitHub 克隆后）

```bash
git clone https://github.com/<你的用户名>/camera-selector.git
cd camera-selector

# 需要 Python 3.10+
python serve_ui.py
# 浏览器打开提示的地址，默认 http://127.0.0.1:8877/
```

| 页面 | 地址 |
|------|------|
| 选型主页 | `/` |
| 机型对比 | `/compare.html` |
| 品牌芯片 | `/brand_sensors.html` |

数据文件：`scrapers/storage/clean/ALL_cameras_list.json`（约 1 万+ 机型）。  
仓库**不包含**原始抓取 HTML（`scrapers/storage/raw/`，体积大），需要重新爬取时再跑各品牌 adapter。

### 重建总表 / 清洗

```bash
python -m scrapers.lib.clean_catalog           # 可选：规范化接口等
python -m scrapers.lib.build_master_catalog    # 合并 clean → ALL_cameras_list.json
python serve_ui.py
```

> **AI / 协作者交接**：见 [`交接.md`](./交接.md)。改动日志见 [`修改.md`](./修改.md)。

## 阶段

| 阶段 | 状态 | 说明 |
|------|------|------|
| 1. 分品牌采集 | ✅ 主盘完成 | 面阵 `*_cameras` + 线阵 `*_linescan_cameras` |
| 2. 总表与分类 | ✅ | `python -m scrapers.lib.build_master_catalog` |
| 2b. 数据清洗 | ✅ | 接口 / 颜色波段 / 镜头口等规范化 |
| 3. 选型 UI | ✅ | `python serve_ui.py` |

## 总表字段

`class_primary`、`scan_type`、`brand_key`、`sensor`、`res`、`fps` / `line_rate_khz`、`interface`、`color`、`lens_mount`、`pixel_um` 等。  
面阵 + 线阵合并进 `ALL_cameras_list.json`。

### 清洗（建议在总表前跑）

```bash
python -m scrapers.lib.clean_catalog           # 写回 clean JSON/CSV；备份到 clean/_backup_before_clean/
python -m scrapers.lib.clean_catalog --dry-run
python -m scrapers.lib.build_master_catalog    # 清洗后重建总表
```

## 快速命令

```bash
cd C:\Users\22082\camera-selector

# 示例：Basler
python -m scrapers.brands.basler.adapter

# PCO / Excelitas（面阵，已排除线扫/附件）
python -m scrapers.brands.pco.adapter
python -m scrapers.brands.pco.adapter --refresh-urls   # 重新发现产品 URL

# Teledyne DALSA 线阵 / TDI / CIS（与面阵输出分离）
python -m scrapers.brands.dalsa.adapter_linescan
python -m scrapers.brands.dalsa.adapter_linescan --from-cache

# 海康机器人 线阵 CL + CIS
python -m scrapers.brands.hikrobot.adapter_linescan
python -m scrapers.brands.hikrobot.adapter_linescan --from-cache

# Vieworks 线阵 VL + Hybrid TDI (VT)
python -m scrapers.brands.vieworks.adapter_linescan
python -m scrapers.brands.vieworks.adapter_linescan --from-cache

# 埃科光电 I-TEK 线阵
python -m scrapers.brands.itek.adapter_linescan
python -m scrapers.brands.itek.adapter_linescan --from-cache

# 大华/华睿 iRAYPLE 线阵 L 系列
python -m scrapers.brands.dahua.adapter_linescan
python -m scrapers.brands.dahua.adapter_linescan --from-cache

# 汇川视觉 Inovance 线阵 ICX / HC-CAM（与面阵分开）
python -m scrapers.brands.inovance.adapter_linescan
python -m scrapers.brands.inovance.adapter_linescan --from-cache
# 输出: inovance_linescan_cameras.*  桌面: 汇川_线阵相机列表.xlsx
# 面阵: python -m scrapers.brands.inovance.adapter

# 鑫图 Tucsen TDI 线阵 Gemini / Dhyana 9KTDI（与科学面阵分开）
python -m scrapers.brands.tucsen.adapter_linescan
python -m scrapers.brands.tucsen.adapter_linescan --from-cache
# 输出: tucsen_linescan_cameras.*  桌面: 鑫图_Tucsen_线阵相机列表.xlsx

# NED 日本线扫 Ryugan / CLISBee-A / Rainbow / SU（仅线阵）
python -m scrapers.brands.ned.adapter
python -m scrapers.brands.ned.adapter --from-cache
# 输出: ned_linescan_cameras.*  桌面: NED_线阵相机列表.xlsx

# JAI 线阵 Sweep / Sweep+ / Wave
python -m scrapers.brands.jai.adapter_linescan
python -m scrapers.brands.jai.adapter_linescan --from-cache

# 度申 Do3Think 线阵
python -m scrapers.brands.do3think.adapter_linescan
python -m scrapers.brands.do3think.adapter_linescan --from-cache

# 迈德威视 MindVision 线阵
python -m scrapers.brands.mindvision.adapter_linescan
python -m scrapers.brands.mindvision.adapter_linescan --from-cache

# 博视像元 BOPIXEL 线阵/TDI
python -m scrapers.brands.bopixel.adapter_linescan
python -m scrapers.brands.bopixel.adapter_linescan --from-cache

# Teledyne e2v 线阵 UNiiQA+ / ELiiXA+ / OctoPlus
python -m scrapers.brands.e2v.adapter_linescan
python -m scrapers.brands.e2v.adapter_linescan --from-cache

# Basler 线阵 racer / racer 2 / TDI
python -m scrapers.brands.basler.adapter_linescan
python -m scrapers.brands.basler.adapter_linescan --from-cache

# 滨松 Hamamatsu 线阵/TDI/X射线线扫
python -m scrapers.brands.hamamatsu.adapter_linescan
python -m scrapers.brands.hamamatsu.adapter_linescan --from-cache
python -m scrapers.brands.hamamatsu.adapter_linescan --no-xray   # 只要光学 TDI

# Chromasens（Allied Vision 线扫；亦写作 CHROMASENSE）
python -m scrapers.brands.chromasens.adapter_linescan
python -m scrapers.brands.chromasens.adapter_linescan --from-cache

# Crevis 크래비스（韩国工业相机；面阵+线阵）
python -m scrapers.brands.crevis.adapter
python -m scrapers.brands.crevis.adapter --from-cache
python -m scrapers.brands.crevis.adapter --linescan-only

# 长光辰芯 Gpixel 线阵/TDI/SWIR **传感器**（非整机；勿与锐芯微混）
python -m scrapers.brands.gpixel.adapter_linescan
python -m scrapers.brands.gpixel.adapter_linescan --from-cache
# 输出: gpixel_linescan_sensors.{json,csv,xlsx}

# 锐芯微 Brigates 线阵相机 + 传感器/模组（分开输出）
python -m scrapers.brands.brigates.adapter_linescan
python -m scrapers.brands.brigates.adapter_linescan --from-cache
python -m scrapers.brands.brigates.adapter_linescan --cameras-only
python -m scrapers.brands.brigates.adapter_linescan --sensors-only
# 相机: brigates_linescan_cameras.*  传感器: brigates_linescan_sensors.*

# Emergent / EVT 线阵 PACE + ACCEL + PINNACLE
python -m scrapers.brands.emergent.adapter_linescan
python -m scrapers.brands.emergent.adapter_linescan --from-cache

# 博视像元 BOPIXEL（高速面阵 JSON）
python -m scrapers.brands.bopixel.adapter

# ARTRAY（日站 EN 规格表）
python -m scrapers.brands.artray.adapter

# Teledyne Photometrics（科学 sCMOS）
python -m scrapers.brands.photometrics.adapter

# Teledyne Princeton Instruments（PI 科学相机）
python -m scrapers.brands.princeton.adapter
python -m scrapers.brands.princeton.adapter --from-cache

# 深视智能 SinceVision / SSZN（高速相机 + Solis sCMOS）
python -m scrapers.brands.sszn.adapter
python -m scrapers.brands.sszn.adapter --from-cache

# 千眼狼 Revealer / 中科君达（高速相机 + sCMOS）
python -m scrapers.brands.revealer.adapter
python -m scrapers.brands.revealer.adapter --from-cache

# Photron FASTCAM（高速相机）
python -m scrapers.brands.photron.adapter
python -m scrapers.brands.photron.adapter --from-cache

# AOS Technologies（高速相机）
python -m scrapers.brands.aos.adapter
python -m scrapers.brands.aos.adapter --from-cache

# Phantom Vision Research（高速相机 TMX/T/KT/VEO/Miro/S/4K）
python -m scrapers.brands.phantom.adapter
python -m scrapers.brands.phantom.adapter --from-cache

# iX Cameras i-SPEED（高速相机 7/5/2 系列）
python -m scrapers.brands.ixcameras.adapter
python -m scrapers.brands.ixcameras.adapter --from-cache

# NAC Image Technology MEMRECAM（高速相机 ACS/GO/MX/Q/HX）
python -m scrapers.brands.nac.adapter
python -m scrapers.brands.nac.adapter --from-cache

# IO Industries（工业面阵 CXP/CL/SDI · Redwood/Victorem/Flare/Volucam）
python -m scrapers.brands.ioindustries.adapter
python -m scrapers.brands.ioindustries.adapter --from-cache

# IDT Integrated Design Tools（高速 XStream Mini / CrashCam / Os / Y）
python -m scrapers.brands.idt.adapter
python -m scrapers.brands.idt.adapter --from-cache

# BlueVision / TECHNO HORIZON（多光谱棱镜 面阵+线阵 分开输出）
python -m scrapers.brands.bluevision.adapter
python -m scrapers.brands.bluevision.adapter --from-cache
python -m scrapers.brands.bluevision.adapter --linescan-only
python -m scrapers.brands.bluevision.adapter --area-only
# 面阵: bluevision_cameras.*  线阵: bluevision_linescan_cameras.*
# 桌面: BlueVision_面阵相机列表.xlsx / BlueVision_线阵相机列表.xlsx

# Raptor Photonics（科学 CCD/EMCCD + VIS-SWIR/eSWIR + X-Ray）
python -m scrapers.brands.raptor.adapter
python -m scrapers.brands.raptor.adapter --from-cache
# 输出: raptor_cameras.*  桌面: Raptor_相机列表.xlsx

# NIP 앤아이피（韩国 SWIR InGaAs · PAMINA 面阵 + TAMINO 线阵）
python -m scrapers.brands.nip.adapter
python -m scrapers.brands.nip.adapter --from-cache
python -m scrapers.brands.nip.adapter --linescan-only
python -m scrapers.brands.nip.adapter --area-only
# 面阵: nip_cameras.*  线阵: nip_linescan_cameras.*
# 桌面: NIP_面阵相机列表.xlsx / NIP_线阵相机列表.xlsx

# 鑫图 Tucsen（福州；科学/显微面阵）
python -m scrapers.brands.tucsen.adapter

# 图谱光电 ToupTek（杭州：显微/制冷/科学/工业/多接口）
python -m scrapers.brands.touptek.adapter
python -m scrapers.brands.touptek.adapter --from-cache
python -m scrapers.brands.touptek.adapter --microscopy-only

# SONY 工业相机 XCG/XCL/XCU（0531 离线）
python -m scrapers.brands.sony.adapter

# Andor Oxford Instruments（科学 sCMOS/EMCCD）
python -m scrapers.brands.andor.adapter

# Matrix Vision / Balluff（工业 USB3/GigE）
python -m scrapers.brands.matrixvision.adapter

# 凌云光 LUSTER（自有 LBAS/LB6000/CB/SH/ST，不含代理品牌）
python -m scrapers.brands.luster.adapter
python -m scrapers.brands.luster.adapter --from-cache

# 导入 Sensor.xlsx 芯片库
python -m scrapers.lib.import_sensor_xlsx
```

各品牌：`python -m scrapers.brands.<brand>.adapter`（见 `scrapers/brands/*/STRATEGY.md`）。

## 产出（`scrapers/storage/clean/`）

| 文件 | 说明 |
|------|------|
| `<brand>_cameras.json/csv/xlsx` | 各品牌面阵机型 |
| `<brand>_sensors.json/csv` | 从相机反推的芯片（有 PN 时） |
| `sensor_library.json/csv` | **主芯片库**（xlsx + 相机反推） |
| 桌面 `*_面阵相机列表.xlsx` | 各品牌导出副本 |

## 数据源

- `data/Sensor.xlsx`（自桌面复制）
- 各厂家官网（见 `STRATEGY.md`）
- 部分品牌辅助：`Desktop/面阵对比分析表0531.xlsx`
