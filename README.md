# RoboPower · 机器人供电系统智能设计助手

#嘉立创EDA AI生态热身赛

首个场景是 24 V 电机支路和共享 CAN。按输入配置生成可编辑原理图、线束接线表和材料清单，回读嘉立创专业版网表核对改版结果。此仓库从立项审核通过后开始。所有演示参数仅用于软件测试。

## 来源与范围

参赛前已在个人分电板预研中实践嘉立创 CLI、文件格式与网表核对。这里独立实现配置、生成、变更比较与校验，不包含旧工程或历史。格式依据本机专业版 doc format、doc api 和个人预研经验。AI 辅助编码，核心不依赖模型服务。没有台架或实物验收结论。

## 使用方法

需要 Python 3.10+。在当前目录运行，生成阶段仅使用标准库。用一个新的目录名复跑，已有目录会被拒绝。回读阶段需要已启动的嘉立创 EDA 专业版，实测版本 4.1.128。未加入 PATH 时，请将环境变量 LCEDA_EXE 设为本机程序路径。

~~~powershell
python -m unittest -v
python robopower.py examples/dual.json out/run/dual
python robopower.py examples/dual.json out/run/quad --previous out/run/dual --branches 4
python robopower.py examples/full_7s.json out/run/full_7s
python verify.py out/run/dual out/run/quad out/run/full_7s
~~~

在每个输出目录的 project 内打开 .eprj3，保留 sch 子目录。wiring.csv 是电机端子表，bom.csv 为设计预期，native.csv 和 native.net 为专业版原始导出，readback.json 记录逐脚及物料比对。change.json 给出支路、用量和端子变化。hardware_review.json 单独列出未通过的实物审查项。验收 C 在单元测试中覆盖越界、线序冲突和缺规格。examples/harness.json 是手写测试基线。未使用真实线束和采购数据。

## 7S 设计边界

- 假定每节满充 4.20 V，七串上限为 29.4 V。20 V 是控制电源模板下限，电芯和 BMS 可能要求更早停止放电。按 [RS02 产品资料](https://robstride.com/products/robStride02)，电机端范围 24–60 V。低于 24 V 将在报告中明确为超出规格。实测压降和采样误差须留裕量。
- R3、R4、C5 和 J7 提供 1/19 母线采样，须复核 ADC 输入、瞬态钳位和掉电反灌。建议在接近下限时预警，保证机械支撑后退出助力。出现欠压或通信异常须锁存，禁止自动恢复。这里只生成采样电路和审查提示，控制器固件、独立断能、急停及硬件联锁未实施。
- F0 和电机支路采用外接直流保险位。Q1 为初始断电反接场景的 P 沟道方案，D1 限制栅源电压。不能覆盖母线带电反插、热插拔、控制线反灌。需要带防呆的电源接口、预充和独立断能。D2 仅吸收短脉冲，核对钳位通流、布线电感与电容耐压。J9 只提供外接制动泄放端口，满充或 BMS 拒绝回灌时必须另有足够的吸能装置。
- J8 暂用 [TSR 1-4850WI](https://www.tracopower.com/tsr1wi-datasheet) 非隔离降压，5 V、最大 1 A，F7 为数据手册建议的慢断候选。复核启动、短路恢复、温升、输入滤波和 PTC 压降。模块下方禁布线，外壳脚按直插版预留，装配需核对厂家图。
- CAN 以收发器总线侧为起点。示例约定电机接口从 1 到 4 为支路正、地、L、H。不能直接套用到 XT30 混合接口。D3 预留低电容双线保护，JP1 默认断开，只在物理末端按需接入 120 Ω。按 [TI 物理层指南](https://www.ti.com/lit/an/slla270/slla270.pdf) 规划连续参考面、短支线和双绞主干。四路逻辑并联不等于允许四根长星形线。上板前核对 H/L、终端和地偏移，负载瞬变下验波形和错误计数。
- 可选 loads 字段包含 branch_dc_a、branch_peak_a、peak_ms、control_5v_a、fault_a、regen_j。采用相同支路同时工作的保守电机电流求和，未计入辅助电源。未给出实测数据前，保险丝、MOS、铜厚铜宽、过孔、接插件和热管理均待定。软件示例不作生产文件或穿戴依据。母线短路能力、分断能力、熔断配合、栅极瞬变、回馈及温升须单独验证。
