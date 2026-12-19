# RoboPower · 机器人供电系统参数化设计工具

#嘉立创EDA AI生态热身赛

首个场景是 24 V 电机支路和共享 CAN，设计对象是机器人分电板，当前实际应用为外骨骼供电。按输入配置生成可编辑原理图、线束接线表、材料清单和生产工艺清单，回读嘉立创专业版网表核对改版结果。这里的 RoboPower 是本地参数化设计工具/插件，不是自主运行的 Agent。此仓库从立项审核通过后开始。所有演示参数仅用于软件测试。

## 快速开始

日常使用可在 Windows 资源管理器中双击 `start_robopower.cmd` 打开图形界面，也可在仓库根目录运行：

```powershell
python desktop_app.py
```

界面提供 Rev D2 评审包生成、Rev D 参数文件选择、打开已有嘉立创工程、离线复核、最近结果定位和原理图预览。启动后会展示最近评审包实际导出的原理图，操作期间切换到真实运行日志，完成后返回结果预览。生成前会检查参数与嘉立创专业版连接。新结果写入 `out/dual_rev_d2_review_时间/`，不会覆盖旧目录。界面调用原有审查脚本，不替代原理图、PCB 或实物验证。

如果图形界面无法启动，可运行 `python quick_start.py` 使用命令行菜单。图形界面会从现有评审包打开实际原理图 PNG 和 PCB 评审 PDF。入口不需要额外 Python 包，图形界面使用 Python 自带的 Tkinter。

当前工作流如下。参数配置 → 嘉立创生成与网表回读 → BOM、线束和工艺资料导出 → 离线文件复核。整个过程由本机脚本执行，不会自主决策或调用模型服务。所有输出仍是设计评审资料，未通过硬件实测，不能直接投产、接电池带载或装入外骨骼使用。

首次安装完整依赖时运行 `python -m pip install -r requirements.txt`。只查看工程或流程无需安装额外 Python 包。

## 生产工艺与接口策略

- 默认工艺是嘉立创 SMT 加手焊和外接线束混装。电阻、电容、小型二极管、MSOP 和 SOT 器件进入 `smt_bom.csv`。TO-220、直插降压模块、端子、插座和大体积电容进入 `hand_assembly.csv`。XT60、Amass XT30(2+2)、外接保险和制动端口进入 `external_harness.csv`。
- 电池接口按 XT60。电机设备侧按 Amass XT30(2+2) 的 2 个电源触点和 2 个信号触点建模。板端保留可替换的锁扣端子，工具会输出固定脚序的转接线束提示。实际电机插头仍须断电逐针核对。
- CAN、使能、5 V 和采样信号优先使用带锁扣的 JST-XH 2.5 mm 或板端 KF128 端子。电池、电机、CAN 主干和制动泄放禁止使用杜邦线。杜邦线只能作为低速调试台的临时连接。
- `connector_plan.csv` 记录板端和设备端接口族。换座子时，工具检查脚数、逻辑脚序、安装形式、锁扣、额定值和应力释放，并在改版工程中生成 `connector_change.json`。
- `production_review.csv`、`smt_bom.csv`、`hand_assembly.csv` 和 `external_harness.csv` 是装配评审资料。它们不代表嘉立创已经确认贴装可行，也不代表器件和线束已经通过实物验证。
- 配置文件可用 `assembly.manual_refs` 和 `assembly.smt_refs` 覆盖单个位号的工艺归类，工具会拒绝未知位号或同一位号同时出现在两组里。

![双路分电板 Rev C 装配评审](docs/validation/rev_c.png)

[目标验收表](docs/validation/README.md) · [PCB 俯视图](docs/validation/top.png) · [原生检查数据](docs/validation/checks.json) · [硬件待核实项](docs/validation/hardware_review.json)

**仅供软件和装配评审。** 当前未验证实物载流、故障切断、回馈吸收及外骨骼整机与穿戴安全，不能据此直接投产、接电带载或装机使用。

## Rev C · 双路分电板评审包

[导出与复验说明](docs/rev_c.md) · [原生检查摘要](docs/validation/rev_c.json) · [装配俯视图](docs/validation/rev_c_top.png)

## Rev D2 · 双路保护、生产与线束评审包

[Rev D 说明与铜层试算限制](docs/rev_d.md) · [目标验收表与复现用例](docs/validation/README.md)

生成的嘉立创工程和审查报告保存在本机 `out/` 目录，不纳入 Git。按下方命令可重新生成评审文件。

Rev D2 将电机默认关闭、正反向过流检测、5 V 辅助支路锁断、RS02 逐针线束表、F407 终端检查、宽铜回流试算、接口替换和混装工艺清单纳入同一评审流程。板内 6 A 总电机路径只是提高后的铜层试算工况，保护器件仍按 4.5 A 保守筛查线记录。它不能替代故障电流、温升、回馈吸收、波形和实物安全测试。

Rev C 的手动复现命令如下。Rev D2 的手动命令见 [Rev D 说明](docs/rev_d.md)。日常操作建议使用上方菜单，以免误用默认 Rev C 配置。

~~~powershell
python build_review.py out/dual_rev_c_fit --revision C
python build_review.py out/dual_rev_c_fit --offline-check
~~~

首条命令从空目录创建独立双路工程并导出评审文件。第二条命令在无编辑器的环境复核文件。请为每次生成使用新目录，目标已存在时会拒绝写入。

## 来源与范围

参赛前已在个人分电板预研中实践嘉立创 CLI、文件格式与网表核对。这里独立实现配置、生成、变更比较与校验，不包含旧工程或历史。格式依据本机专业版 doc format、doc api 和个人预研经验。AI 辅助编码，核心不依赖模型服务。没有台架或实物验收结论。

## 双路分电板接线复核

[端子对照、保护路径与实测清单](docs/dual_wiring.md) · [独立复核结果](docs/validation/dual_audit.json)

运行 `python dual_audit.py out/my_dual` 可离线检查已有双网表。双路 PCB 复检也自动执行此项。检查规则直接按功能写入 dual_audit.py，不读取生成器的引脚表。仅适用于当前双路 Rev B。

## 双路 3D 基础版（无覆铜和安装孔）

在已启动嘉立创专业版的环境运行下列命令，在新目录重建 120 × 82 mm 的双层评审板，自动对副本执行源文件、网表、模型 UUID、原理图和 PCB DRC 检查。

~~~powershell
python review_3d.py out/my_dual
python review_3d.py out/my_dual --check-only
~~~

打开输出目录中 project/RoboPower_2.eprj3，进入 RoboPower_Dual PCB 后使用 3D 预览。首次加载需要能访问系统模型库。库模型由专业版库检索得到，仓库仅包含模型引用。叠层规则取自个人 41 号预研的 stackup.json。沿用自绘焊盘，库模型只用于装配查看。parts.csv 将候选采购信息和纯外形参考分开。为避免关联未经核对的物料编码，不向原生 BOM 写入供应商编号。

双路板有 27 个位号和 22 个模型。J1、J9 是直焊引线，F0、F1、F2 为外接保险引线孔，必须配合外部保险使用。Q1、C2、C3、F7、F8、J2、J3、J4、J7、J8 和 JP1 仅用参考模型。未确定电容耐压及降额、保护件分断能力、热阻、压降、CAN 波形和模块安装公差。板框、铜厚和装配空间待机械核对。没有集成制动吸收和独立断能。禁止直接投产、接电池带载或装入外骨骼使用。四路样例只生成原理图。

## 使用方法

需要 Python 3.10+。核心参数化配置生成使用标准库。完整测试、Gerber/铜层审查依赖 `requirements.txt` 中的 Python 包。用一个新的目录名复跑，已有目录会被拒绝。回读阶段需要已启动的嘉立创 EDA 专业版，实测版本 4.1.128。未加入 PATH 时，请将环境变量 LCEDA_EXE 设为本机程序路径。

~~~powershell
python -m pip install -r requirements.txt
python -m unittest -v
python robopower.py examples/dual.json out/run/dual
python robopower.py examples/dual.json out/run/quad --previous out/run/dual --branches 4
python robopower.py examples/full_7s.json out/run/full_7s
python verify.py out/run/dual out/run/quad out/run/full_7s
~~~

上述命令覆盖双路、从双路改为四路、7S 满充三个可运行场景。预期网络数、端子数、异常处理和板级检查结果见[目标验收表](docs/validation/README.md)。在每个输出目录的 project 内打开 .eprj3，保留 sch 子目录。wiring.csv 是电机端子表，bom.csv 为设计预期，native.csv 和 native.net 为专业版原始导出，readback.json 记录逐脚及物料比对。change.json 给出支路、用量和端子变化。hardware_review.json 单独列出未通过的实物审查项。验收 C 覆盖越界、线序冲突和缺规格。examples/harness.json 是手写测试基线。未使用真实线束和采购数据。

## 7S 电池和支路预算

本版按单包 7S、3 Ah、10 A 设计。电池端按 XT60 母头理解，分电板用 XT60 公头短引线接 J1 的两个焊线孔。J1-1 接正极 RAW，J1-2 接负极 GND。见 battery_lead.csv。端子编号指板上焊线孔，连接前按实物极性复核。未选择更大电池的电流额定值。

| 电池侧项目 | 暂定电流 |
|---|---:|
| 整包预算 | 10 A |
| 5 V 降压输入预留 | 0.5 A |
| 设计余量 | 1.5 A |
| 电机合计 | 8 A |
| 双路或四路等分 | 4 A 或 2 A 每路 |

0.5 A 和 1.5 A 是可复查的设计假设。5 V 输出候选仍为 1 A。负载、损耗、启动浪涌与 BMS 持续和峰值规格均待测。容量 3 Ah 不参与电流预算。未获得短时放电曲线前，所有电机同时工作的持续和峰值直流母线电流均按 8 A 合计进行软件筛查。未填实测负载的报告保留待核实状态。此规则不会主动限制实际硬件电流，不能替代保险、短路分断、驱动器限流或反向充电能力校核。

## 7S 设计边界

- 假定每节满充 4.20 V，七串上限为 29.4 V。20 V 是控制电源模板下限，电芯和 BMS 可能要求更早停止放电。按 [RS02 产品资料](https://robstride.com/products/robStride02)，电机端范围 24–60 V。低于 24 V 将在报告中明确为超出规格。实测压降和采样误差须留裕量。
- R3、R4、C5 和 J7 提供 1/19 母线采样，须复核 ADC 输入、瞬态钳位和掉电反灌。建议在接近下限时预警，保证机械支撑后退出助力。出现欠压或通信异常须锁存，禁止自动恢复。这里只生成采样电路和审查提示，控制器固件、独立断能、急停及硬件联锁未实施。
- F0 和电机支路采用外接直流保险位。Q1 为初始断电反接场景的 P 沟道方案，D1 限制栅源电压。不能覆盖母线带电反插、热插拔、控制线反灌。需要带防呆的电源接口、预充和独立断能。D2 仅吸收短脉冲，核对钳位通流、布线电感与电容耐压。J9 只提供外接制动泄放端口，满充或 BMS 拒绝回灌时必须另有足够的吸能装置。
- J8 暂用 [TSR 1-4850WI](https://www.tracopower.com/tsr1wi-datasheet) 非隔离降压，5 V、最大 1 A，F7 为数据手册建议的慢断候选。复核启动、短路恢复、温升、输入滤波和 PTC 压降。模块下方禁布线，外壳脚按直插版预留，装配需核对厂家图。
- CAN 以收发器总线侧为起点。示例约定电机接口从 1 到 4 为支路正、地、L、H。不能直接套用到 XT30 混合接口。D3 预留低电容双线保护，JP1 默认断开，只在物理末端按需接入 120 Ω。按 [TI 物理层指南](https://www.ti.com/lit/an/slla270/slla270.pdf) 规划连续参考面、短支线和双绞主干。四路逻辑并联不等于允许四根长星形线。上板前核对 H/L、终端和地偏移，负载瞬变下验波形和错误计数。
- 可选 loads 字段包含 branch_dc_a、branch_peak_a、peak_ms、control_5v_a、fault_a、regen_j。采用相同支路同时工作的保守电机电流求和，电机和辅助电源分别列账。未给出实测数据前，保险丝、MOS、铜厚铜宽、过孔、接插件和热管理均待定。软件示例不作生产文件或外骨骼装机依据。母线短路能力、分断能力、熔断配合、栅极瞬变、回馈及温升须单独验证。
