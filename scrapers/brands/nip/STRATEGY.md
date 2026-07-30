# NIP（韩国 앤아이피）策略

## 品牌

**NIP Co., Ltd.**（앤아이피，New Idea Provider）  
韩国光明 / 京畿道；官网历史域名：http://www.nip.co.kr  

自研 **SWIR InGaAs** 工业/科学相机（2013 起国产化）：

| 产品族 | 扫描 | 说明 |
|--------|------|------|
| **PAMINA** | 面阵 | SWIR 0.9–1.7 µm，QVGA / VGA，TEC+风扇 |
| **TAMINO** | 线阵 | SWIR InGaAs 1K / 2K，非制冷高线频 |

中文代理商常称「韩国 NIP 工业相机」（西安立鼎光电等）。

## 分类

- 面阵：`area_mv` + secondary `special_waveband`（SWIR）
- 线阵：`*_linescan_cameras` → `linescan`
- 非真高速主键

## 命令

```bash
python -m scrapers.brands.nip.adapter
python -m scrapers.brands.nip.adapter --from-cache
python -m scrapers.brands.nip.adapter --linescan-only
python -m scrapers.brands.nip.adapter --area-only
```

## 输出

- `nip_cameras.*`（面阵 PAMINA）
- `nip_linescan_cameras.*`（线阵 TAMINO）
- 桌面：`NIP_面阵相机列表.xlsx` / `NIP_线阵相机列表.xlsx`

## 数据源

- 官方/业界：visionsystem.co.kr 产品说明、EC21 PAMINA 规格
- 代理：leadingoe / 屹持光电等中文页
