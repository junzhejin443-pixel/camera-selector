# Photron（FASTCAM）策略

## 品牌

**株式会社フォトロン / Photron Limited**（中国：活图隆上海）  
中文站：https://www.photron.com.cn/  
英文：https://photron.com/  
日本：https://www.photron.co.jp/

产品：FASTCAM 超高速 / 高速摄像机（科研、汽车碰撞、流体、DIC/PIV 等）。

## 范围

| 系列 | 说明 |
|------|------|
| Orion | Orion S40（BSI+CDS） |
| Nova S | S6 / S9 / S12 / S16 / S20 |
| Nova R | R3-4K / R5-4K |
| Mini | AX50/100/200, UX50/100, WX, W2/W5, R3/R5-4K, CX |
| MH6 | MH6 / MH6 LT（多头分离式） |
| Stream | INFINICAM |

排除：分析软件、偏光测量系统、停售 SA 系列（除非 `--include-eol`）。

## 主数据源

中文产品一览 + 详情页规格表：  
`https://www.photron.com.cn/product/index.html`

## 命令

```bash
python -m scrapers.brands.photron.adapter
python -m scrapers.brands.photron.adapter --from-cache
```

## 输出

- `photron_cameras.{json,csv,xlsx}`
- 桌面：`Photron_相机列表.xlsx`
