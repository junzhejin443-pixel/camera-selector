# 欧姆龙（Omron Sentech）面阵相机策略

## 品牌关系

- 中文：欧姆龙  
- 工业相机主体：**Omron Sentech**（型号 `STC-*` / 部分 `FS-*` 线扫）  
- 官网产品站：https://sentech.co.jp/  
- 0531 表字段为 `SenTech`（约 206 行），**默认不用离线表**

## 主数据源（在线）

1. WordPress REST：`GET /wp-json/wp/v2/products`  
2. 分类 `products_cate` 中 slug 含 `areacamera` 的面阵类目  
3. 详情页 HTML 规格表：`https://sentech.co.jp/en/products/{slug}`

过滤：`Camera Type = Area Scan Camera`（排除线扫）。

## 字段

型号 / 分辨率(H×V) / 传感器 / 快门 / 光学尺寸 / 像元 / 帧率 / 接口 / 颜色 / C-mount / URL

## 命令

```bash
python -m scrapers.brands.omron.adapter
python -m scrapers.brands.omron.adapter --max-detail 30   # 试跑
```

## 输出

- `omron_cameras.*` / `omron_sensors.*`
- 桌面：`欧姆龙_面阵相机列表.xlsx`
