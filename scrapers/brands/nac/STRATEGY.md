# NAC Image Technology（MEMRECAM）策略

## 品牌

**nac Image Technology, Inc.**（日本）  
官网：https://www.nacinc.com/

产品：MEMRECAM 超高速 / 高速摄像机（汽车碰撞、弹道、流体、科研）。

## 范围（在售为主）

| 系列 | 型号 | 说明 |
|------|------|------|
| ACS | ACS-1 M60 / M40 · ACS-3 M16 | 超高速 1MP 旗舰 |
| GO | GO-12 / GO-9 · GO-4K | 紧凑智能 / 4K |
| MX | MX-5 | 多头车载碰撞 |
| Q | Q2m | 紧凑多头（Q1 停产） |
| HX | HX-7s | 高分辨率 5MP 平台 |

排除：像增强器（UVi/SUVi）、纯附件、档案级停产机（除非备注）。

## 主数据源

- https://www.nacinc.com/products/
- https://www.nacinc.com/products/memrecam-high-speed-digital-cameras/

## 命令

```bash
python -m scrapers.brands.nac.adapter
python -m scrapers.brands.nac.adapter --from-cache
```

## 输出

- `nac_cameras.{json,csv,xlsx}`
- 桌面：`NAC_相机列表.xlsx`
