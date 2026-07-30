# 滨松 Hamamatsu 线阵 / TDI 策略

## 范围

Hamamatsu Photonics 官网（EU EN）**相机**线扫相关：

| 类目 | 说明 |
|------|------|
| TDI cameras | 可见光 TDI 整机 `C10000-801` |
| Board-level TDI | 板级 `C10000-A01` |
| X-ray line scan | `C14300` / `C14960` 系列 |
| Dual energy X-ray line | `C11800` 系列 |
| X-ray TDI | `C12300` / `C17300` 系列 |

官网**几乎没有**普通工业 CMOS 线阵（如 2K–16K GigE 面阵式线扫）；主力是 **TDI** 与 **X 射线线扫/TDI**。

## 数据源

1. 类目页嵌入 JSON 卡片：`typeName` / `detailUrl` / `method[]`
2. 产品详情页 HTML 规格表（单列或 **多 Type number 并列表格**）

基址：`https://www.hamamatsu.com/eu/en/product/cameras/...`

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.hamamatsu.adapter_linescan
python -m scrapers.brands.hamamatsu.adapter_linescan --from-cache
python -m scrapers.brands.hamamatsu.adapter_linescan --no-xray   # 只要光学 TDI
```

## 输出

- `scrapers/storage/clean/hamamatsu_linescan_cameras.{json,csv,xlsx}`
- 桌面：`滨松_线阵相机列表.xlsx`
