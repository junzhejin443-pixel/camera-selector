# Raptor Photonics 策略

## 品牌

**Raptor Photonics Ltd.**（北爱尔兰 Larne）  
官网：https://www.raptorphotonics.com/

科学 / 监控 / 航天 OEM：CCD、EMCCD、InGaAs VIS-SWIR、eSWIR（T2SL）、X-Ray。

## 范围

| 系列 | 技术 | 说明 |
|------|------|------|
| Owl | VIS-SWIR / SWIR InGaAs | 320–2560 分辨率，CL / CXP / GigE / 模拟 |
| Ninox | 深冷 VIS-SWIR / eSWIR | 真空制冷科学 SWIR |
| Kestrel | eSWIR T2SL | 0.9–2.5 µm 扩展 SWIR |
| Eagle | 科学 CCD | e2v CCD47-10 / CCD42-40，PentaVac -90°C |
| Hawk | EMCCD | HD 背照 EMCCD 极微光 |
| Eagle XV / XO | X-Ray CCD | 真空内 / 开窗直检 |

排除：纯 OEM 板卡无型号页、配件/镜头。

## 分类

- 主键：`scientific`（科学 CCD / EMCCD / 深冷 SWIR / X-Ray）
- secondary：`special_waveband`（Owl/Ninox/Kestrel 波段标签）
- **非**真高速主键（Owl 640 S 满幅 300 fps 仍挂 scientific）

## 命令

```bash
python -m scrapers.brands.raptor.adapter
python -m scrapers.brands.raptor.adapter --from-cache
```

## 输出

- `raptor_cameras.*`（约 20 款面阵科学/SWIR）
- 桌面：`Raptor_相机列表.xlsx`
