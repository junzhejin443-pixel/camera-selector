# Phantom（Vision Research / AMETEK）策略

## 品牌

**Vision Research, Inc.**（AMETEK）· 品牌 **Phantom**  
英文：https://www.phantomhighspeed.com/  
中文：https://www.phantomcameras.cn/  
中国代理资料：https://www.highspeedcameras.com.cn/

产品：超高速 / 高速摄像机（科研、弹道、汽车、DIC/PIV、电影等）。

## 范围

| 系列 | 说明 |
|------|------|
| TMX | BSI 超高速 1MP（7510/6410/5010） |
| T | BSI 紧凑/4MP（T4040/T2540/T3610/T2410/T2110） |
| KT | 紧凑科研 BSI（KT8xx/12xx/16xx） |
| VEO / VEO-E | 通用科研/教学 |
| Miro C/N | 小型加固/碰撞 |
| **C** | **新碰撞系列 C540J / C980J（170G，JB3）** |
| S | 机器视觉 CXP 流式 |
| 4K | Flex4K / VEO4K |

排除：照明（Cavitar）、分析软件、纯附件。

## 主数据源

- 约克科技产品页（中文参数摘要）
- phantomcameras.cn 系列页
- 英文站详情（若可访问）

## 命令

```bash
python -m scrapers.brands.phantom.adapter
python -m scrapers.brands.phantom.adapter --from-cache
```

## 输出

- `phantom_cameras.{json,csv,xlsx}`
- 桌面：`Phantom_相机列表.xlsx`
