# ADIMEC (Teledyne Adimec) 面阵策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| Camera Portfolio | https://www.adimec.com/cameras/camera-portfolio/ |
| 系列表 | Sapphire / Quartz / Diamond / Diamond UV / Diamond SWIR |

过滤 Portfolio 中 **Market 含 Machine Vision**（排除 Global Security / Healthcare）。

系列表补：分辨率 WxH、像元、Mono/Color、接口。

## 离线

0531 有 ADIMEC 27 行；**默认不用**。

## 命令

```bash
python -m scrapers.brands.adimec.adapter
```

## 输出

- `adimec_cameras.*` / `adimec_sensors.*`
- 桌面：`ADIMEC_面阵相机列表.xlsx`
