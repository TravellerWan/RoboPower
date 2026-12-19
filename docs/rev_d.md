# RoboPower 双路分电板 Rev D

本目录是 Rev D 软件评审包。它把电机母线开关、欠压/过压窗口、正反向过流检测、5 V 辅助支路锁断、CAN 保护和 RS02 线束复核分开记录。

## 生成与复核

在仓库根目录运行

```powershell
python -m unittest -q
python build_review.py out/dual_rev_d_review --revision D --spec examples/rev_d.json
python build_review.py out/dual_rev_d_review --offline-check
python fabrication_audit.py out/dual_rev_d_review --ppm 40 --output out/dual_rev_d_review/gerber_audit.json
python can_review.py out/dual_rev_d_review
python dc_review.py out/dual_rev_d_review out/dual_rev_d_review/dc_review.json --mesh 4 6 --foil 35 70
```

`project/RoboPower_2.eprj3` 是可编辑工程。`exports` 是嘉立创专业版原生导出文件。

## Rev D 设计界限

- 输入模板仍是 7S、3 Ah、10 A、电池侧 XT60 母头，板侧采用 XT60 公头短引线。
- RS02 接口按手册脚序记录为正、负、CAN_L、CAN_H。电机端输入低于 24 V 时只报告欠压风险，不保证启动。
- 电机默认关闭。LTC4368-2 负责外部背靠背 N 沟道 MOS 的正反向过流检测，以及欠压/过压窗口。R8 是 8 mΩ、2 W 候选，正向动作阈值按公差计算约为 4.95 至 7.58 A。
- 5 V 输出由 TSR 1-4850WI 候选提供，再通过 TPS2553DBVR-1 候选分配到控制板。当前软件筛查线是 0.60 A。TPS2553-1 的锁断、引脚方向和限流结果仍需按实物、数据手册和台架测试核对。
- C2 为 220 µF、63 V 候选。板上电容从 29.4 V 到 33 V 的理想能量差约 0.025 J，不能吸收电机回馈。J9 仍是外接制动吸收接口，满充和 BMS 拒绝回灌时必须有经过验证的吸收装置。
- CAN 走线保持同层 0.32 mm，Rev D 没有信号过孔。J2、J3、J4 三端子的高低线平面路径差最大约 2.29 mm。这个数字不代表阻抗或通信验收，JP1 默认断开，只能按物理端点接入终端。
- 双面 GND 覆铜、120 × 82 mm 板框和 4 个 3.2 mm 非金属化安装孔已由原生导出和独立 Gerber 栅格复核确认。安装孔、端子、螺钉、线束弯折和壳体仍未做实物机械验收。
- `dc_review.json` 只估算 PCB 铜层和孔壁的理想压降，未计入电池、保险、接插件、焊点、MOS、采样电阻、PTC 或降压模块压降。它不能给出板卡额定载流量。

## F407VE 连接提醒

`examples/f407_case.json` 只用于检查你目录中 STM32F407VE v5.5 原理图的已知风险。该图的 CAN 收发器侧画有 120 Ω 终端，USB VBUS 和外部 5 V 不能同时接入。工具会要求两个物理端点各有一个 120 Ω，并拒绝 USB VBUS 与 J8 同时供电。若实际控制板不是这块，使用 `controller: "unknown"` 并重新核对。

## 选料状态

当前 Rev D 评审包有 30 个候选状态、11 个需要人工复核的主动器件或接口和 6 个外接位置。JP1 已关联到 2.54 mm 双针外形候选，但插帽默认不装。候选库证据不能代替采购批次、封装方向、额定电流、温升、分断能力和安全认证。

## 放行限制

此版本仍是设计评审资料。未完成电池故障电流与保险分断、预充、独立急停、回馈吸收、CAN 波形和误码、控制板上电时序、MOS SOA、热测试、实际 XT30/XT60 线束、安装空间及穿戴安全验证。禁止直接下单、带电池带载或穿戴使用。
