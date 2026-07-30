# VRmagic 面阵相机策略

## 官网现状

- `vrmagic.com` / `vrmagic-imaging.com` 已重定向至 **Haag-Streit** 医疗模拟器站点，**工业相机目录不可再在线抓取**。
- 工业线历史上为 **VRmRIC10** 系列 10GigE Vision 相机。

## 数据源

| 优先级 | 来源 | 说明 |
|--------|------|------|
| 1 | 桌面 `面阵对比分析表0531.xlsx` 品牌=VRMagic | 5 款 VRmRIC10-*M 面阵 |
| 2 | VRmRIC10-X User Guide（公开 PDF） | 确认 10GigE / Global / Mono+Color 可配 |
| 3 | 按传感器惯例展开彩色变体 | IMX*/CMV* 增加 `*C` 型号（标注 expanded） |

## 系列

| 型号 | 接口 | 说明 |
|------|------|------|
| VRmRIC10-* | 10GigE（兼 2.5/5G） | 工业 10 GigE Vision，IP65/67 |

## 命令

```bash
python -m scrapers.brands.vrmagic.adapter
python -m scrapers.brands.vrmagic.adapter --no-expand-color
```

## 输出

- `vrmagic_cameras.*` / `vrmagic_sensors.*`
- 桌面：`VRMagic_面阵相机列表.xlsx`
