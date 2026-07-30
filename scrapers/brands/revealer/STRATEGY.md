# 千眼狼 Revealer（中科君达）策略

## 品牌

**合肥中科君达视界技术股份有限公司**（千眼狼 / Revealer）  
官网：https://www.gaosuxiangji.com/  
英文：https://www.revealerhighspeed.com/

产品：超高速/高速摄像机、sCMOS 科学相机、DIC/PIV 测量系统（本适配器以**相机**为主）。

## 范围

| 系列 | 分类页 id | 说明 |
|------|-----------|------|
| ACE | 116 | 超高速 40k–65k fps |
| NEO | 7 | 高灵敏度高速 |
| S | 115 | 大内存高速 |
| M Pro / GR | 77 | 小尺寸 / 实时传输 |
| G_Pro | 80 | 高分辨率高速 |
| sCMOS | 83 | Lux / Qbit / Gloria |

排除：DIC / PIV / 摄影测量 / 图像分析系统（非整机相机）。

## 数据源

详情页 `性能参数` 键值表（型号、分辨率、满幅帧率、像元、接口等）。

## 命令

```bash
python -m scrapers.brands.revealer.adapter
python -m scrapers.brands.revealer.adapter --from-cache
```

## 输出

- `revealer_cameras.{json,csv,xlsx}`
- 桌面：`千眼狼_相机列表.xlsx`
