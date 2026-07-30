# Matrix Vision（Balluff）工业面阵相机策略

## 品牌

MATRIX VISION GmbH — 现并入 **Balluff** Vision Solutions。  
原站 `matrix-vision.com` 多跳转 Balluff（本环境常 **403**）。  

数据源改用：

| 来源 | URL |
|------|-----|
| Balluff 技术文档 HTML | `https://assets.balluff.com/documents/DRF_*`（BVS CA-SF / GX / GV 等） |
| 历史产品页（Wayback） | `web.archive.org` 上 mvBlueFOX3 / mvBlueCOUGAR-X 对比表 |

## 系列对照

| MATRIX VISION | Balluff | 接口 |
|---------------|---------|------|
| mvBlueFOX3 | BVS CA-SF | USB3 Vision |
| mvBlueCOUGAR-X | BVS CA-GX | GigE Vision |
| mvBlueCOUGAR / GV | BVS CA-GV | 5GigE 等 |
| mvBlueFOX / MLC / IGC | BVS CA-MLC/IGC | USB2 板级 |

型号同时保留 **Balluff 订货号** 与 **MV 旧型号**（如 `BVS CA-SF2-xxxx` / `mvBlueFOX3-2xxx`）。

## 排除

- 智能相机 mvBlueGEMINI（系统级）
- 纯软件 SDK

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.matrixvision.adapter
```

## 输出

- `scrapers/storage/clean/matrixvision_cameras.*`
- 桌面：`MatrixVision_面阵相机列表.xlsx`
