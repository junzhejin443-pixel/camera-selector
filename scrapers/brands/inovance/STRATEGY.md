# 汇川视觉 (Inovance Vision) — area-scan strategy

## Brand
- 南京汇川视觉技术有限公司
- Site: http://www.inovance-iv.cn/ （HTTPS 证书异常，用 HTTP）
- 产品多为 **华睿 OEM**（详情页厂商字段），以汇川视觉渠道销售

## Sources
1. Spec table: `/products_list_2/13343036.html`  
   列：工业相机、像元、网口协议、色彩、分辨率、曝光、芯片、传感器
2. Category lists:
   - `/products_list/2.html` 面阵相机
   - `/products_list/3.html` 大面阵相机
3. Detail pages: `/products_detail/{id}.html`  
   摘要行：`面阵相机-黑白-Gige-130万-1/2" cmos`

## Scope
- 面阵 + 大面阵：`adapter.py`
- **线阵**：`adapter_linescan.py` → `products_list/16`，型号 ICX* / HC-CAM*

## Run
```bash
# 面阵
python -m scrapers.brands.inovance.adapter
python -m scrapers.brands.inovance.adapter --from-cache

# 线阵
python -m scrapers.brands.inovance.adapter_linescan
python -m scrapers.brands.inovance.adapter_linescan --from-cache
```

## Outputs
- `inovance_cameras.*` + 桌面 `汇川_面阵相机列表.xlsx`
- `inovance_linescan_cameras.*` + 桌面 `汇川_线阵相机列表.xlsx`

## 线阵说明
| 系列 | OEM | 分辨率档 |
|------|-----|----------|
| ICX | 华睿 iRayple | 4K / 8K，GigE 或 Camera Link |
| HC-CAM | 和谦 | 8K / 16K |

详情页规格偏少；水平分辨率由型号规则推断（ICX042→4K、ICX081→8K、HC-…-16S→16K）。行频/像元若详情无披露则留空。
