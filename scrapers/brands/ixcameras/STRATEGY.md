# iX Cameras（i-SPEED）策略

## 品牌

**iX Cameras Ltd.**（源自 Olympus 高速成像业务）  
官网：https://www.ix-cameras.com/

产品：i-SPEED 超高速 / 高速摄像机（科研、PIV、DIC、弹道、工业）。

## 范围（在售）

| 系列 | 型号 | 说明 |
|------|------|------|
| i-SPEED 7 | 717 / 721 / 727 | 旗舰 AST 传感器，最高 2.45M fps |
| i-SPEED 5 | 509 / 511 / 514 | Full HD 中端，最高 1M fps |
| i-SPEED 2 | 203 | 紧凑入门 |

排除：已停产 **i-SPEED 3**（仅配件/维修支持）、软件与纯附件（CDUe/JBOX 等）。

## 主数据源

- https://www.ix-cameras.com/high_speed_camera_lineup.php
- https://www.ix-cameras.com/7-Series/
- https://www.ix-cameras.com/high-speed_cameras_for_slow_motion_analysis.php
- https://www.ix-cameras.com/compact_high_speed_cameras.php

## 命令

```bash
python -m scrapers.brands.ixcameras.adapter
python -m scrapers.brands.ixcameras.adapter --from-cache
```

## 输出

- `ixcameras_cameras.{json,csv,xlsx}`
- 桌面：`iX_Cameras_相机列表.xlsx`
