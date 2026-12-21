# RoboPower · 机器人分电板设计工具

#嘉立创EDA AI生态热身赛 · 工具生态赛道

**在嘉立创里选一个插座，直接看接线、核对设备端信号，或试换另一种座子。** 运行时只用扩展内的本地规则与模板，无需另开工作台、登录模型或先导出 PCB。

[下载 v0.2.2 扩展](docs/validation/robopower.eext)　·　[24 秒操作演示](docs/validation/v02_tour.gif)　·　[安装与实测范围](docs/extension.md)　·　[开发记录](docs/retrospective.md)

在嘉立创 EDA 专业版的“高级 → 扩展管理器 → 导入”选择 `robopower.eext`。勾选“显示在顶部菜单”。打开 PCB，点 **RoboPower → 分电板助手**。窗口较窄时，点“高级”右边的 [小箭头](docs/validation/v021_native_menu.png)。

## 先试一次 CAN 核线

在双路示例板点 **电机 1 → 试查 CAN 反接**。看第 3、4 脚的红色提示，再点 **演示正确接法**。演示数据有单独标记，真实接线须另核设备端定义。

| 专业版中的电机 1 | 面板测试中粘贴设备信号后发现反接 |
|---|---|
| ![查看 J3 的四个脚](docs/validation/v021_native_motor.png) | ![第 3 和 4 脚的设备信号与板端冲突](docs/validation/v02_manual.png) |

- **核自己的线**　点“核对线束”，按板端脚号填入设备信号，也可以把 Excel 的信号列粘进第一格。已有 CSV 或 JSON 可直接拖入。示例文件有 [错针表](examples/can_flipped.csv) 和 [逐脚表](examples/can_j3.json)。
- **找接口**　在“当前 PCB”页按 `/` 或点“全部”，输入位号、网名、型号或功能。点“定位”让嘉立创选中它。想固定查看一个接口时，关闭“跟随选中”。画布和面板位号不一致时，点右上角刷新。
- **试换 J8**　点 **5 V → XH 2.50**，看 [换座预览](docs/validation/v02_socket.png)。1 脚仍为 CTRL5，2 脚仍为 GND。J8 撤下候选 C474952，J7 保留原料号。可撤销，也可按模板另存。
- **调整装配**　在 [模板设计](docs/validation/v02_template.png) 点装配行，搜 C1 或 C28233，把 C1 右侧的 SMT 点成手焊。[同料的 C8、C9 保持贴片](docs/validation/v02_parts.png)。输入过大时 [电流栏会说明限制](docs/validation/v02_limit.png)。

**另存使用内置模板，不覆盖当前 PCB。** 当前板自定义的走线、额外器件与参数不会自动带入。模板识别只比较编号脚、网络和三个插座封装。新插座、配对件和方向仍需核实。专业版实测记录见 [J8 读板](docs/validation/v021_native_home.png) 和 [保存结果](docs/validation/v020_native_saved.png)。24 秒演示采用面板回放。

保存后解压 ZIP，用专业版打开 `project` 下的 `.eprj3`。接线看 `wiring.csv`，装配看 `smt_bom.csv`、`hand_assembly.csv` 和 `external_harness.csv`。扩展换座时另附 `socket_changes.csv`。板图编辑、2D、3D 和完整 DRC 交给嘉立创。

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
