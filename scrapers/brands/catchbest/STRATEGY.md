# 凯视佳 (CatchBEST) 面阵相机策略

## 官网限制

`www.catchbest.com` 对本环境 **HTTP 403 / HTTPS TLS 失败**，无法直连。

## 数据源

| 优先级 | 来源 | 说明 |
|--------|------|------|
| 1 | Wayback `id_` 产品列表 | http://www.catchbest.com/product/ 及 class 分类页（2024 快照） |
| 2 | 桌面 `面阵对比分析表0531.xlsx` 品牌=凯视佳 | 65 款 MU3* 完整参数 |

## 系列

| 前缀 | 接口 | 说明 |
|------|------|------|
| MU3* | USB3 | Jelly / 经典 USB3 面阵 |
| MUC* | USB2 | 微型 USB2 |
| CB-lgA* / CB-LGA* | USB3 | lg 系列全局快门 |
| HU3* | USB3 | 高速/大面阵 |
| MG* | GigE | 千兆网系列（离线表） |

## 命令

```bash
python -m scrapers.brands.catchbest.adapter
python -m scrapers.brands.catchbest.adapter --offline-only
```

## 输出

- `catchbest_cameras.*` / `catchbest_sensors.*`
- 桌面：`凯视佳_面阵相机列表.xlsx`
