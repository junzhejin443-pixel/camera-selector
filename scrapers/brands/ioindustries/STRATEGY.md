# IO Industries 策略

## 品牌

**IO Industries Inc.**（加拿大）  
官网：https://www.ioindustries.com/

产品：工业/特种高速面阵相机（CoaXPress、Camera Link、SDI），及 Volucam 内录相机。

## 产品线

| 系列 | 接口 | 说明 |
|------|------|------|
| Redwood | CXP / CXP-over-Fiber | 5–65MP 高速工业 |
| Victorem | CXP | 0.4–26MP 紧凑工业 |
| Flare CX | CXP | 12–48MP 高吞吐 |
| Flare CL | Camera Link | 2–12MP |
| Volucam | SDI / 10GbE | 内置 SSD 录制 |
| SDI POV | SDI | 2K/4K/8K 小型 POV |

## 主数据源

- https://www.ioindustries.com/camera-selector （完整型号/分辨率/帧率表）
- 各系列 Features / Specifications 页

## 命令

```bash
python -m scrapers.brands.ioindustries.adapter
python -m scrapers.brands.ioindustries.adapter --from-cache
```

## 输出

- `ioindustries_cameras.{json,csv,xlsx}`
- 桌面：`IO_Industries_相机列表.xlsx`

## 分类说明

主键 **面阵工业相机**（非 kfps 真高速内录）。高帧率 CXP 型号可作 secondary 高速吞吐。
