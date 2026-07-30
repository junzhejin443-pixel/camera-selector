# IDT（Integrated Design Tools）策略

## 品牌

**Integrated Design Tools, Inc.**（IDT Vision）  
官网：https://idtcameras.com/ · 经销：https://www.delimaging.com/

产品：高速摄像机（科研、碰撞、流式录制）。

## 范围

| 系列 | 说明 |
|------|------|
| XStream Mini (XSM) | 超紧凑流式/录制，至 5K |
| CrashCam Mini (CCM) | 200G 车载碰撞 |
| Os | 密封紧凑 Os4/7/8/10 |
| MotionPro Y | 经典 Y3/Y4/Y5/Y7 |

排除：纯处理器（RT Thunderbolt）、软件、配件。

## 主数据源

- idtcameras.com 产品页（常封锁爬虫）
- DEL Imaging / 经销商规格表

## 命令

```bash
python -m scrapers.brands.idt.adapter
python -m scrapers.brands.idt.adapter --from-cache
```

## 输出

- `idt_cameras.{json,csv,xlsx}`
- 桌面：`IDT_相机列表.xlsx`
