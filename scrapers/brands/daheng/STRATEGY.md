# 大恒图像（DAHENG IMAGING）面阵爬数方案

## 站点

- 中文站 `www.daheng-imaging.com` 有 WAF，requests 难直爬
- **英文站** `https://en.daheng-imaging.com` 可用
- 相机索引：`/index.php?m=content&c=index&a=lists&catid=2`
- 系列列表：`/index.php?m=content&c=index&a=prolists&catid={id}`
- 规格在系列页 HTML 表格：`Model / Resolution / Frame Rate / Sensor / Pixel Size / Data Interface / Spectrum`

## 系列

MER3 / MER2 / ME2S / ME2P / MARS / VEN / MER 等（排除镜头、采集卡）

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.daheng.adapter
```
