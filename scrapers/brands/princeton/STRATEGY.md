# Princeton Instruments（PI）策略

## 品牌

**Teledyne Princeton Instruments**（常称 **PI**）  
现挂 Teledyne Vision Solutions：  
https://www.teledynevisionsolutions.com/company/about-teledyne-vision-solutions/teledyne-princeton-instruments/

科学 CCD / sCMOS / EMCCD / ICCD / InGaAs 相机（光谱与成像）。

## 数据源

产品页规格表（`/products/<slug>/?vertical=tvs-princeton-instruments`）：

| 系列 | slug |
|------|------|
| COSMOS | cosmos |
| BLAZE | blaze |
| NIRvana | nirvana |
| SOPHIA | sophia |
| PIXIS | pixis |
| ProEM | proem |
| PI-MTE3 | pi_mte3 |
| PyLoN | pylon |
| PI-MAX 4 | pi_max4 |
| KURO | kuro |
| PyLoN IR | pylon_ir |
| SCION | scion |
| LANSIS | lansis |

## 命令

```bash
python -m scrapers.brands.princeton.adapter
python -m scrapers.brands.princeton.adapter --from-cache
```

## 输出

- `princeton_cameras.{json,csv,xlsx}`
- 桌面：`PI_Princeton_科学相机列表.xlsx`
