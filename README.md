# RoboPower · 机器人分电板设计工具

#嘉立创EDA AI生态热身赛 · 工具生态赛道

**直接在嘉立创里查插座、核线和换座。** 打开 PCB，选中接口，进入 **RoboPower → 分电板助手**。上半区显示当前板的脚号、网络和已读到的型号。要核一条线束，选对应位号并点“核对线束表”。不用另开工作台或导出板图。

[下载嘉立创扩展 · robopower.eext](docs/validation/robopower.eext)　·　[嘉立创实际窗口](docs/validation/extension_native.png)　·　[实测与复现](docs/extension.md)　·　[开发记录](docs/retrospective.md)

**首次使用**　在嘉立创EDA专业版的“高级 → 扩展管理器 → 导入”选择 `robopower.eext`。已安装列表中可以勾选“显示在顶部菜单”。窄窗口下展开顶部小箭头，未置顶时从“高级”里找。无需启动 Python 或模型服务。

## 换一个插座

![在专业版找到分电板助手、试换 J8 并另存工程](docs/validation/extension_start.png)

在双路模板的 **J8** 旁点 **XH 2.50**。脚序仍是 1 脚 `CTRL5`、2 脚 `GND`，J8 撤下候选编号 `C474952`，J7 原有编号保留。新插座、配对件和方向待核。点 **另存双路工程与清单**，解压 ZIP，保留整个目录，用专业版打开 `project` 下的 `.eprj3`。

**当前板和新工程分开处理。** 扩展读取当前板，可在原生画布选中和缩放到器件。新工程来自内置模板，当前板自定义的走线、元件或参数不会自动复制。陌生板默认只读，选“按模板新建分电板”才进入独立模板。模板识别只比较编号脚、网络和三个插座封装，未核对其余几何。

接线看 `wiring.csv`，工艺分到 `smt_bom.csv`、`hand_assembly.csv` 和 `external_harness.csv`。扩展换座时另附 `socket_changes.csv`。基础功能按本地规则运行。板图编辑、2D、3D 和完整 DRC 使用嘉立创原生能力。

**想试核线**　在同一块板选 J3，点“核对线束表”，选 [CAN 错针样例](examples/can_flipped.csv)。[第 3、4 脚会标出 CAN H/L 反接](docs/validation/extension_can.png)。这是人为设置的错误。换成 [J3 逐脚样例](examples/can_j3.json) 后，两处冲突都会消失。实际接线须另核设备端定义。

## 当前能做什么

| 任务 | 产物与范围 |
|---|---|
| 双路分电板 | 可编辑的嘉立创 EDA 原理图与 PCB、接线表、SMT/手焊/外接清单 |
| 四路扩展 | 原理图、接线与装配清单，目前没有四路 PCB |
| 自定义规划 | 扩展按单路电流规划 1–8 路预算，离线试用页还可逐路设置信号和负载。仅输出规划 |
| 已有 PCB 复核 | 扩展直接读板、定位、核线。离线试用页可读取支持的 `.epcb2`，查料、对比部分改版对象和直线走线 |

## 复核边界

默认工程为 7S、20–29.4 V 输入，主电池按 3 Ah、10 A 整包预算示例。20 V 时模板会提示电机欠压。电机合计 4.5 A、控制板 5 V / 0.60 A 是当前筛查工况，不能当成这块板已经实测的连续载流能力。控制支路是否带电与电机欠压状态也需分别判断。

默认双路工程在嘉立创 EDA 专业版 4.1.128 复核过网表、重铺铜、DRC 和飞线，记录为 0 项违规、0 根飞线。该结果只对应默认样例。换座或修改参数后仍应在专业版重新检查。

软件不会替代完整的原生 DRC，也不会从任意 PCB 自动推断真实线束。外部 PCB 检查仅覆盖支持的板图对象。实物温升、反接、短路分断、浪涌、回馈、CAN 波形和急停尚未验证，不能据此直接投产或接电池带载。

## 无需安装的试用方式

[下载离线体验包 · 8.2 MB](docs/validation/RoboPower_D3K2_try.zip)　·　[一分钟上手](docs/trial_start.txt)　·　[原工作台演示](docs/validation/d3k2_demo.mp4)　·　[验收记录](docs/validation/README.md)

解压后双击 `RoboPower_D3K2.html`。首页直接换座，点击装配数量看分组。“布线细节”中保留铜层、网络、泪滴和开尔文检查。“已有板复核”保留导入文件、物料冲突和改版对照。体验包附 CAN 反接、物料冲突和换座对照样例。

![离线试用页在换座时直接显示接线和物料变化](docs/validation/robopower_mainline.png)

## 工程记录和复现

- [热身赛复盘 · 换一个插座，哪几份资料要跟着改](docs/retrospective.md)
- [D3K2 布线修改与检查记录](docs/d3k2_log.md)
- [试用包验收用例和复跑方式](docs/validation/README.md)
- [公开参考资料及其用途](docs/studio_research.md)
- [D3KT 原走线加泪滴独立文件](docs/validation/RoboPower_D3KT.zip)

项目需求来自机器人供电和改板场景。热身赛立项审核通过后，在独立仓库开发。Codex 参与了代码实现与测试。工作台运行时使用本地模板和规则，没有外部模型服务。提交过程和技术依据保存在 Git 历史及开发记录中。

在仓库根目录使用 Python 3.10+ 检查体验包和扩展。前两条命令只用标准库。首次运行完整测试时，先把依赖装入项目缓存。

~~~powershell
python trial_package.py --check docs/validation/RoboPower_D3K2_try.zip
python extension_build.py --check docs/validation/robopower.eext
python -m pip install --cache-dir .cache/pip --target .cache/check_deps -r requirements.txt
$env:PYTHONPATH = "$PWD\.cache\check_deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
python -m unittest -q
~~~

完整工作台的启动方式见仓库内 `start_robopower.cmd`。默认在本机运行，闲置后自动退出。
