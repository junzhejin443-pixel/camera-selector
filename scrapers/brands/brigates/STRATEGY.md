# 锐芯微 Brigates 线阵策略

## 品牌

**锐芯微电子**（Brigates Microelectronics，`brigates.com`，昆山）

勿与 **长光辰芯 Gpixel**（`gpixel.com`）混淆。

## 线阵相关类目

| 类目 | URL slug | 产品类型 | 输出 |
|------|----------|----------|------|
| 高速TDI线阵相机 | `gaosutdixianzhenxiangji` | camera | `brigates_linescan_cameras.*` |
| TDI线阵传感器芯片 | `chaogaozhenlutuxiangchuanganqi` | sensor | `brigates_linescan_sensors.*` |
| X光线阵传感器芯片 | `xguangxianzhenchuanganqi` | sensor | 同上 |
| X光线阵传感器模组 | `xshexianxianzhentanceqi` | module | 同上（`product_kind=module`） |

## 数据源

Playwright 打开类目页，解析产品对比表 + 详情页补充。

## 命令

```bash
python -m scrapers.brands.brigates.adapter_linescan
python -m scrapers.brands.brigates.adapter_linescan --from-cache
python -m scrapers.brands.brigates.adapter_linescan --cameras-only
python -m scrapers.brands.brigates.adapter_linescan --sensors-only
```

## 输出

- 相机：`brigates_linescan_cameras.{json,csv,xlsx}` + 桌面 `锐芯微_线阵相机列表.xlsx`
- 传感器/模组：`brigates_linescan_sensors.{json,csv,xlsx}` + 桌面 `锐芯微_线阵传感器列表.xlsx`
