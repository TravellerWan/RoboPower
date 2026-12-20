# RoboPower · 机器人分电板设计工具

#嘉立创EDA AI生态热身赛　·　工具生态赛道　·　D3K2

**[下载原走线加泪滴版 D3KT](docs/validation/RoboPower_D3KT.zip)**　保留 D3K 的 266 段走线及原有 88 个泪滴，在 GND、VBUS、GATE、BUCK5 的直角分支内侧补 30 个原生泪滴，合计 118 个。保留 T 形中心线及原有取样、CAN，未改焊盘或过孔。解压后打开 project 内的 .eprj3。[重铺前后原生复核](docs/validation/d3kt_native.json) 均为 0 违规、0 飞线。编辑器原始保存件的显示偏好提示另列，交付原始生成件。两档导出铜图未见开短路，开尔文复查通过。未实测。可用 python branch_drops.py out/branch_copy 生成新副本。下方工作台保留 D3K2 斜分支方案。

**改了插座，原来的线束还能用吗？** RoboPower 能把两个版本的孔位叠在一起，逐脚对照网络，标出 CAN 接反和物料冲突。也能从 7S 双路模板生成可编辑的嘉立创 EDA 专业版工程、接线表和三份装配清单。

**[下载免安装体验包 · 8.2 MB](https://raw.githubusercontent.com/TravellerWan/RoboPower/main/docs/validation/RoboPower_D3K2_try.zip)**　·　[看 1 分 59 秒演示](docs/validation/d3k2_demo.mp4)　·　[分段说明](docs/video_description.txt)　·　[用例和验收结果](docs/validation/README.md)　·　[开发记录](docs/d3k2_log.md)

解压整个 [体验包](docs/validation/RoboPower_D3K2_try.zip)，双击 **RoboPower_D3K2.html**。在 Edge 上已验证，无需安装 Python、登录模型服务或上传板图。想编辑生成的原理图和 PCB，再使用嘉立创 EDA 专业版。

![首屏展示双路板，点 J3 查看线束，点下方开尔文查看 R8 的实际铜形](docs/validation/d3k2_studio.png)

[![D3K2 的取样、栅极、CAN 和回流改线对照](docs/validation/d3k2_turns.png)](docs/d3k2_log.md)

## 第一次用，试着找出三个问题

|想查什么|点哪里|能看到什么|
|---|---|---|
|电机线束有没有接反|点板上 **J3** 进入核线，试一次 CAN 反接|3、4 脚之间出现两条交叉红线，右侧分别给出期望值。点 **恢复样例** 清除冲突|
|同一颗电容用在哪些位置|在 **改板复核 → 查料定位** 搜索 `C28233`，选中 C8，再试一次错料|C1、C8、C9 同料。给 C1 误绑另一颗电容后，容值、耐压、封装同时报警。撤下对照表恢复|
|电流取样会不会把功率走线的压降也算进去|回 **设计台 → 开尔文**，点 **去掉 R8.1**，再点 **试一次盘外并线**|正常铜图上取样线与主干分开。错误示例中两者仍经红线连通。点 **移除红线再测**，观察恢复|

|[逐针核线](docs/validation/d3k2_wire.png)|[查料和定位](docs/validation/d3k2_bom.png)|
|---|---|
|![J3 的 CAN H 和 L 接反](docs/validation/d3k2_wire.png)|![C1 对照料有三项冲突](docs/validation/d3k2_bom.png)|

## 改自己的板，或生成新工程

**检查已有板图**　打开 **改板复核 → 打开 PCB**。第一次打开的板图作为 A，第二次打开的作为 B。可先试包里的 `compare/A_default.epcb2` 和 `compare/B_J8_XH.epcb2`。J8 的孔距从 5.08 变为 2.50 mm，118 个原引脚保留原网。选择 **布线检查**，指定 R8 和 U2，追踪两根取样线。其他板可选自己的位号。

- 读取单板 .epcb2 文本文件，限 12 MB、1500 个位号、8192 个焊盘，支持顶面未镜像、按 90° 整数倍旋转的器件。打开的板图只读。直线初筛跳过复杂铜区、弧线和泪滴，发现不支持的对象请回编辑器核对。
- **导出复核包** 保存本次检查的冲突、已阅状态、线束、改版和数量变化。可读 `review.json` 或 CSV，供同伴复核。设计台不会把导入的板图、假设的错线或错料写入工程。

**生成可编辑工程**　在设计台选模板、填工况和换座方案，在 **接线与装配** 调整分单，再点 **下载嘉立创工程**。完整解压，保留子目录，用专业版打开 `project` 下的 `.eprj3`。本机服务版点 **生成嘉立创工程**，每次都在 `out` 新建目录。

|操作|改变的内容|
|---|---|
|选择双路 PCB|120 × 82 mm，47 个位号、118 个电气脚、26 网。含原理图、板图、双面 GND、接线表和装配清单|
|独立更换 J7、J8、J10|每个板座可选 5.08 mm 端子或 XH 2.50 mm 候选。联动封装、孔位、走线、丝印、泪滴及填充。XH 仍需核实机械尺寸和型号，未绑定旧端子的 3D 模型|
|更换电机或 CAN 线束|调整设备端说明和转接要求。板上 J3、J4 为 5.08 mm 端子，艾迈斯 XT30(2+2) 在设备端|
|扩成四路|53 个位号、136 个电气脚。增加两路端子、两只支路保险和两颗 CAN 保护器件。**四路仅有原理图、接线和装配清单**|
|通用规划|自定义 1–8 路、电压、电流和预留量。逐路选 CAN、RS-485、UART 或仅供电，导出预算与接线任务，无电路图|
|调整装配|默认嘉立创 SMT 加手焊和外接。双路基线为 30 个贴片候选、11 个手焊和 6 个外接位。C1 改手焊后变为 29、12、6|

|[控制板接口换座](docs/validation/d3k2_socket.png)|[从双路到四路](docs/validation/d3k2_quad.png)|
|---|---|
|![两套孔位叠加，只修改 J8](docs/validation/d3k2_socket.png)|![四路增加 6 个位号和 18 个脚](docs/validation/d3k2_quad.png)|

## 开尔文取样、泪滴和回流

R8 是 8 mΩ 两端分流电阻。两根 0.23 mm 顶层细线分别从焊盘引到 U2 的 SENSE 和 VOUT。将 U2 上移 1 mm 并调整入盘后，中心线围成的回路从 25.60 缩小到 16.69 mm²，减少 **34.8%**。这项几何变化不能直接换算为测量精度。

|[正常取样](docs/validation/d3k2_kelvin.png)|[故意加上旁路](docs/validation/d3k2_bypass.png)|
|---|---|
|![默认双路实际顶层铜图](docs/validation/d3k2_kelvin.png)|![红色模拟线只作用于图像副本](docs/validation/d3k2_bypass.png)|

默认双路在嘉立创 EDA 专业版 4.1.128 首次打开和重铺铜后均为 **0 项 DRC 违规、0 飞线**。两档 Gerber 与 IPC 检查未见开短路，CAN 全程顶层，最长一组 H/L 路径差 0.0610 mm。换座组合均做离线几何检查，改版后需重新运行原生检查。

![重铺后实际导出的上下两层铜形，均从正面透视](docs/validation/d3k2_gerber.png)

工作台可切顶底层、选网络、开关地铜显示和逐个放大 [86 个原生泪滴](docs/validation/d3k2_drop.png)。对 325 段同层中心线检查焊盘、过孔、分支和交叉位置，直角和锐角共 0 处，最小夹角 108.43°。电机合计 4.5 A 的铜损试算从上一版 D3K 的 92.60 增至 92.93 mW，按未舍入数据增加约 0.34 mW。详见 [工艺检查和代价](docs/d3k2_log.md) 与 [试算数据](docs/validation/d3k2_comparison.json)。

## 电气和装配边界

- 以 7S、3 Ah、10 A 整包为例，20–29.4 V 输入。电池侧 XT60 母头，J1 接公头短引线。5 V 降压支路在电机开关前取电，关电机后控制板仍可能带电。当前分压网络的电机欠压关断标称约 25.46 V，恢复标称约 26.73 V。**20 V 和 24 V 在此模板下均为电机欠压**。5 V 控制支路的输入范围不能用来判断电机能否启动。
- 电机合计按 **4.5 A** 筛查，双路均分每路 2.25 A，5 V 控制板按 **0.60 A** 筛查。6 A 仅作铜层压力试算。实际连续载流能力待测。
- 主路采用背靠背 MOS、LTC4368、分流电阻与瞬态抑制器件，控制电源用独立降压模块和限流开关。F0、各支路保险和 F7 需要外接。J9 是外部制动吸收入口。
- J2 是 CAN 收发器总线侧，顺序为 H、L、地。电机板端为正、地、L、H。实物 2+2 接头须对照厂家视图断电逐针核线，优先固定连接和双绞线。JP1 默认断开，只在总线物理末端按拓扑接入 120 Ω。
- **仅供设计评审。** 未做实物反接、短路分断、浪涌、热插拔、回馈、温升、CAN 波形、急停和防重启验证。不能直接据此投产、接电池带载或穿戴使用。

## 从源码运行

使用 Python 3.10+。在仓库根目录打开 PowerShell，首次安装需联网。启动脚本使用仓库内的缓存目录。

~~~powershell
python -m pip install --cache-dir .cache/pip --target .cache/deps -r requirements_studio.txt
.\start_robopower.cmd
~~~

本机工作台仅监听回环地址，闲置 15 分钟后退出。执行 `python replay.py` 可一次复跑双路、四路、异常恢复、换座和通用规划，逐项比对新工程与体验包。后两条构建命令需使用未占用的输出名。

~~~powershell
$env:PYTHONPATH = "$PWD\.cache\deps"
python replay.py
python studio.py --offline out/RoboPower_D3K2.html
python trial_package.py out/try.zip
python trial_package.py --check out/try.zip
~~~

单文件版预置双路和四路各八种板座组合。手动修改工况或工艺后，浏览器需支持 gzip 解压才能定制导出。定制包保留原生目录、参数和清单，部分计算报告仅本机版生成。将 `design_spec.json` 载入本机版可重跑完整筛查。实际器件模型、装配方向和拧紧空间需在专业版和实物图纸中核实。

## 来源和过程

[开发过程](docs/d3k2_log.md) · [命令与验收表](docs/validation/README.md) · [公开参考](docs/studio_research.md) · [D3 历史](docs/d3_log.md) · [D2 说明](docs/rev_d.md) · [早期实践](docs/legacy.md)

项目需求来自外骨骼电控系统中的机器人供电和改板问题。立项审核通过后在独立仓库开发。此前已有 CLI、文件格式和网表核对实践，叠层规则来源及使用范围见历史记录。开发使用 Codex 辅助编程和测试。运行时使用本地模板与规则，未做外部模型兼容实测。未移入旧工程或旧 Git 历史，未分发个人资料、考试原件或厂商模型库。
