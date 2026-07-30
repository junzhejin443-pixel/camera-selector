# Mikrotron 面阵相机策略

## 品牌现状

Mikrotron 高速相机线 **EoSens** 已并入 **Allied Vision** 目录（原 `mikrotron.de` 重定向至 AV）。

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| Allied Vision Camera Selector API | https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan/cameradata |

过滤：`productFamilyName == EoSens` 或型号以 `EoSens` 开头；`sensorType == area-scan`。

辅证经销商表（可选交叉）：  
https://www.1stvision.com/cameras/family/Mikrotron/EoSens-cameras

## 离线补全

`面阵对比分析表0531.xlsx` 中 `品牌=MIKROTRON` 的 **CAMMC*** 订货号，默认用 `--include-offline` 并入（官网 API 无 CAMMC 编号）。

## 命令

```bash
python -m scrapers.brands.mikrotron.adapter
python -m scrapers.brands.mikrotron.adapter --include-offline
```

## 输出

- `mikrotron_cameras.*` / `mikrotron_sensors.*`
- 桌面：`Mikrotron_面阵相机列表.xlsx`

品牌字段统一为 **Mikrotron**（备注：EoSens / Allied Vision 目录）。
