# Crevis 크래비스（韩国）策略

## 品牌

**CREVIS Co., Ltd.**（韩国龙仁）  
官网：https://www.crevis.co.kr/

工业机器视觉相机（面阵为主，含线阵子类）+ 现场总线 I/O（本适配器**只抓相机**）。

## 范围

| 类目 | depth | 说明 |
|------|-------|------|
| 스탠다드 카메라 | depth2=10 | GigE / USB3 / CL / CXP / Line Scan |
| 편광 카메라 | depth2=11 | 偏振 |
| SWIR | depth2=19 | 短波红外 |
| 3CMOS | depth2=20 | 三板彩色 |

排除：Remote I/O、IPC Vision 整机系统、纯定制文案页。

## 数据源

- 列表：`/Product/productListD3?depth2=...&depth3=...&page_size=60`
- 详情：`/Product/productView?idx=N` 规格表（Sensor / Resolution / fps / Interface…）
- 需 Playwright（短响应/反爬）

## 命令

```bash
python -m scrapers.brands.crevis.adapter
python -m scrapers.brands.crevis.adapter --from-cache
python -m scrapers.brands.crevis.adapter --linescan-only
```

## 输出

- 面阵：`crevis_cameras.{json,csv,xlsx}` + 桌面 `Crevis_面阵相机列表.xlsx`
- 线阵：`crevis_linescan_cameras.*` + 桌面 `Crevis_线阵相机列表.xlsx`（若有）
