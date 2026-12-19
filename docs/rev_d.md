# RoboPower 双路分电板 Rev D2

本目录是 Rev D2 软件评审包。它把电机母线开关、欠压/过压窗口、正反向过流检测、5 V 辅助支路锁断、CAN 保护、RS02 线束复核、接口替换和生产工艺分开记录。RoboPower 是参数化设计工具/插件，不是自主运行的 Agent。

## 生成与复核

在仓库根目录运行

```powershell
python -m pip install -r requirements.txt
python -m unittest -q
python build_review.py out/dual_rev_d_review --revision D --spec examples/rev_d.json
python build_review.py out/dual_rev_d_review --offline-check
python fabrication_audit.py out/dual_rev_d_review --ppm 40 --output out/dual_rev_d_review/gerber_audit.json
python can_review.py out/dual_rev_d_review
python dc_review.py out/dual_rev_d_review out/dual_rev_d_review/dc_review.json --mesh 4 --foil 35 70
```

`project/RoboPower_2.eprj3` 是可编辑工程。`exports` 是嘉立创专业版原生导出文件。

## 铜层试算与计算资源

Rev D2 已保存的铜层试算结果使用 4 px/mm 网格，分别计算 35 µm 和 70 µm 铜厚。一次 6 px/mm 高分辨率试算发生内存分配失败，因此该档没有可用结果。失败时的异常堆栈和峰值内存没有记录，不能据此判断精确的内存需求。

电源网络实际使用 `2 × --mesh` 分辨率。将 `--mesh` 从 4 提高到 6 时，网格像素数约增至 2.25 倍，网络构造还会产生稀疏矩阵和求解器临时数据。脚本默认仅运行 4 px/mm。只有在确认机器有足够空闲内存且没有其他高负载任务时，才显式传入 `--mesh 6`。更高分辨率结果须单独保存并验证，不能替代温升或实物载流测试。

## Rev D 设计界限

- 输入模板仍是 7S、3 Ah、10 A、电池侧 XT60 母头，板侧采用 XT60 公头短引线。
- RS02 接口按手册脚序记录为正、负、CAN_L、CAN_H。电机端输入低于 24 V 时只报告欠压风险，不保证启动。
- 电机默认关闭。LTC4368-2 负责外部背靠背 N 沟道 MOS 的正反向过流检测，以及欠压/过压窗口。R8 是 8 mΩ、2 W 候选，正向动作阈值按公差计算约为 4.95 至 7.58 A。
- 5 V 输出由 TSR 1-4850WI 候选提供，再通过 TPS2553DBVR-1 候选分配到控制板。当前软件筛查线是 0.60 A。TPS2553-1 的锁断、引脚方向和限流结果仍需按实物、数据手册和台架测试核对。
- C2 为 220 µF、63 V 候选。板上电容从 29.4 V 到 33 V 的理想能量差约 0.025 J，不能吸收电机回馈。J9 仍是外接制动吸收接口，满充和 BMS 拒绝回灌时必须有经过验证的吸收装置。
- CAN 走线保持同层 0.32 mm，Rev D 没有信号过孔。J2、J3、J4 三端子的高低线平面路径差最大约 2.29 mm。这个数字不代表阻抗或通信验收，JP1 默认断开，只能按物理端点接入终端。
- 双面 GND 覆铜、120 × 82 mm 板框和 4 个 3.2 mm 非金属化安装孔已由原生导出和独立 Gerber 栅格复核确认。安装孔、端子、螺钉、线束弯折和壳体仍未做实物机械验收。
- `dc_review.json` 只估算 PCB 铜层和孔壁的理想压降，未计入电池、保险、接插件、焊点、MOS、采样电阻、PTC 或降压模块压降。它不能给出板卡额定载流量。
- `layout_review.json` 将 2 oz 叠层规则、5.5 mm 主电源回流、4.4 mm 支路和 6 A 总电机路径作为加强后的设计目标。它是布线试算，不是温升或连接器额定值证明。

## 生产工艺与接口

- 默认 `jlc_smt_mixed`，贴片阻容、小型二极管、U2 和 U3 进入 SMT 清单。TO-220、直插降压模块、端子、JP1 和径向电容进入手焊清单。XT60、电机 Amass XT30(2+2)、外接保险和制动吸收接口进入外接线束清单。
- 板端电机接口保留 KF128 4P 5.08 mm 锁扣端子，设备侧接口按 Amass XT30(2+2) 建模。CAN 输入和低压控制线优先使用带锁扣的 JST-XH 2.5 mm 方案，实际脚序、方向和压接批次必须复核。
- `connector_plan.csv` 与 `connector_change.json` 只描述逻辑脚序和替换约束。它们不会自动替换原生库模型。正式改板前需在嘉立创专业版核对封装、孔径、3D 方向和机械空间。
- 配置文件可用 `assembly.manual_refs` 和 `assembly.smt_refs` 指定简单、昂贵或难焊位号的装配方式，工具会把覆盖结果记录到生产清单中。

## F407VE 连接提醒

`examples/f407_case.json` 只用于检查你目录中 STM32F407VE v5.5 原理图的已知风险。该图的 CAN 收发器侧画有 120 Ω 终端，USB VBUS 和外部 5 V 不能同时接入。工具会要求两个物理端点各有一个 120 Ω，并拒绝 USB VBUS 与 J8 同时供电。若实际控制板不是这块，使用 `controller: "unknown"` 并重新核对。

## 选料状态

当前 Rev D 评审包有 30 个候选状态、11 个需要人工复核的主动器件或接口和 6 个外接位置。JP1 已关联到 2.54 mm 双针外形候选，但插帽默认不装。候选库证据不能代替采购批次、封装方向、额定电流、温升、分断能力和安全认证。

## 放行限制

此版本仍是设计评审资料。未完成电池故障电流与保险分断、预充、独立急停、回馈吸收、CAN 波形和误码、控制板上电时序、MOS SOA、热测试、实际 XT30/XT60 线束、机械安装及外骨骼整机与穿戴安全验证。禁止直接下单、带电池带载或安装到外骨骼上。
