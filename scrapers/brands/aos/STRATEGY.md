# AOS Technologies 策略

## 品牌

**AOS Technologies AG**（瑞士；2025 年底起与 Photron 集团相关）  
官网：https://www.aostechnologies.com/

产品：高速摄像机（PRI 实验室型、VIT 高 G、EM 军规、PROMON 流式）。

## 范围

| 系列 | 环境 | 说明 |
|------|------|------|
| PRI | Non High-G | J/L/M-PRI 科研/工业/车外碰撞 |
| VIT | High-G | L/M/N-VIT 车载碰撞，耐冲击 |
| EM | MIL | N/Q/S-EM 国防/机载 |
| PROMON | Streaming | U750/U800/U1000/2000 HSR/Scope/Streamer |

## 主数据源

- https://www.aostechnologies.com/high-speed-camera/
- https://www.aostechnologies.com/high-speed-cameras/detail/{slug}/
- https://www.aostechnologies.com/high-speed-streaming/detail/{slug}/

## 命令

```bash
python -m scrapers.brands.aos.adapter
python -m scrapers.brands.aos.adapter --from-cache
```

## 输出

- `aos_cameras.{json,csv,xlsx}`
- 桌面：`AOS_相机列表.xlsx`
