# SONY 工业面阵相机策略

## 品牌

Sony Image Sensing Solutions — 工业 Machine Vision 相机（**整机**，不是 IMX 芯片库）。  
欧洲产品站：https://www.image-sensing-solutions.eu/  
系列：**XCG**（GigE）、**XCL**（Camera Link）、**XCU**（USB3）。

## 主数据源

| 来源 | 说明 |
|------|------|
| **离线** `面阵对比分析表0531.xlsx` 总表 `品牌=SONY` | **默认主源**（33 款，参数齐全） |
| 官网 ISS Europe | 型号存在性 / 技术手册 PDF，规格表不全 |

`pro.sony` 机器视觉页常 403；半导站 sony-semicon 是 **芯片**，本 adapter **不抓**。

## 系列

| 前缀 | 接口 |
|------|------|
| XCG-* | GigE Vision |
| XCL-* | Camera Link |
| XCU-* | USB3 Vision |
| XCG-CP* | 偏振 GigE |

型号尾缀常见：`C`/`CR` 彩色，无 `C` 黑白。

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.sony.adapter
python -m scrapers.brands.sony.adapter --xlsx "C:\path\to\面阵对比分析表0531.xlsx"
```

## 输出

- `scrapers/storage/clean/sony_cameras.{json,csv,xlsx}`
- `sony_sensors.*`
- 桌面：`SONY_面阵相机列表.xlsx`
