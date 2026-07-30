# Photonfocus 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| Camera Finder | https://www.photonfocus.com/products/camerafinder/ |

表格列：Product / Sensor / Optical / Resolution / MP / FPS / Interface。

过滤：排除线扫（型号中 `-L` 线扫段，如 `MV1-L2048`、`MV8-L8320`）。  
保留：`MV*-D*` 面阵、3D triangulation 面阵（`3D06` 等）、OEM/BL/DR/HD 等。

## 命令

```bash
python -m scrapers.brands.photonfocus.adapter
```

## 输出

- `photonfocus_cameras.*` / `photonfocus_sensors.*`
- 桌面：`Photonfocus_面阵相机列表.xlsx`
