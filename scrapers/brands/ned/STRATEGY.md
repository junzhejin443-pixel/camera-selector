# NED（日本エレクトロセンサリデバイス）策略

## 品牌

**Nippon Electro-Sensory Devices Corp. (NED)**  
官网：http://www.ned-sensor.com/  
1975 成立，1985 起专攻**线阵相机**（几乎无面阵整机产品线）。

## 产品系列

| 系列 | 说明 |
|------|------|
| **Ryugan** | 高速 CMOS 线扫（2K–16K），GigE / CL / CXP |
| **CLISBee-A / XCM** | 高灵敏 CMOS 单线/双线/三线，CL 为主 |
| **Rainbow** | 彩色线扫（Bayer 双线、三线 RGB） |
| **SU** | 入门 CCD 线扫，CL / GigE 性价比 |

## 数据源

- 官网产品页（EN 常被拦时用缓存 / 代理商规格）
- 型号规则：`RMSL8K100CP` → Mono 8K CXP ~100 kHz
- 公开规格片段（RCDL/RMSL/XCM/SU）

## 命令

```bash
python -m scrapers.brands.ned.adapter
python -m scrapers.brands.ned.adapter --from-cache
```

## 输出

- `ned_linescan_cameras.*`（仅线阵）
- 桌面：`NED_线阵相机列表.xlsx`

## 分类

- 主键：`linescan`（`linescan_only`）
