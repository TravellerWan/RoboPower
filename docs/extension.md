# RoboPower · 嘉立创EDA专业版扩展

2026-12-20 · 热身赛工具生态赛道 · [扩展包](validation/robopower.eext) · [一图上手](validation/extension_start.png) · [首页](../README.md)

## 在板上核接口

1. “高级 → 扩展管理器 → 导入”选择 `robopower.eext`。在已安装列表勾选“显示在顶部菜单”可以缩短入口。扩展不需要访问外部网络、后台服务或自动更新。
2. 选中 PCB 上的连接器，再点“RoboPower → 分电板助手”。窗口较窄时，展开“高级”右边的小箭头。[查看菜单](validation/extension_menu.png)
3. 顶部显示实际读出的位号、脚号、网络、型号与可用的板上料号。换板或重新选中元件后，点“读取当前板”。“在 PCB 定位”会选中对应图元并缩放原生视图。浮窗可拖到旁边或折叠。
4. 点“核对线束表”，选 [CAN 错针样例](../examples/can_flipped.csv)。双路示例板 J3 会显示 [3、4 脚对调](validation/extension_can.png)。再选 [J3 逐脚样例](../examples/can_j3.json) 可看到冲突消失。真实设备须用独立核实的线束定义。板端表不能自行证明设备端接线正确。

自备线束表时，用 UTF-8 保存 CSV 或 JSON。每一行有四列，`ref` 是板端位号，`device_pin` 是设备脚号，`device_signal` 是设备信号，`board_pin` 是接到的板端脚号。每个接口单独一份。扩展使用逐脚格式，旧工作台的 `MOTOR_4P` 简写仅适用于工作台。

插件识别常用 J、P、CN、X、JP、CON 和 F 加数字的位号，也接受已选中的其他器件。“导出当前板接线表”导出这些位号的编号脚。无编号孔不计入，供电预算和额定值不会从网名推断。核线支持单接口 1 至 32 个编号脚，最多 128 KB。重复脚号需要人工核实。

## 做一版新分电板

双路模板按 7S、XT60 电池母头、两路电机及控制板 5 V 供电配置。识别到内置双路模板时，会按当前板的三个控制插座设置初值。只要编号脚、网络或插座封装无法对应，默认停在读板区，选择“按模板新建分电板”仍可从头设计。开始页和原理图页可直接新建。

点击 J8 旁的 **XH 2.50**，直接查看脚序、原候选料号与待核事项。展开“电流、线束与装配”可以单独把 C1 等器件分给手焊。按“另存双路工程与清单”后，解压 ZIP，在嘉立创打开 `project` 下的 `.eprj3`。双路、四路各有 8 组插座组合，四路仅有原理图。规划模式只输出同额分配的支路接线与参数，逐路混合协议仍可在试用页配置。

| 问题 | 看的文件 |
|---|---|
| 每根线接哪一脚 | `wiring.csv` |
| 换座后要改哪一项 | 换座时的 `socket_changes.csv` |
| 哪些件送 SMT、手焊或外接 | `smt_bom.csv`、`hand_assembly.csv`、`external_harness.csv` |
| 候选型号与风险 | `production_review.csv` |
| 复用本次设置 | `design_spec.json`，可载入工作台 |

**另存只用内置模板**。识别到双路板也不会复制任意板上的改线、额外器件或实测参数。扩展不写回原 PCB，不自动切换工程。换座需按实物图纸确认封装和配对方向，重铺铜并运行原生 DRC。没有实测硬件放行结论。

## 实测与复现

- **客户端**　嘉立创EDA专业版 4.1.128，本地双路工程副本，普通窗口，半离线模式。扩展管理器导入 v0.1.0 并启用，菜单打开了[实际浮窗](validation/extension_native.png)。图元接口返回 47 个位号，扣除 U1 的两个无编号孔后有 118 个编号脚。J8 引脚为 CTRL5、GND。板端返回型号 KF128-5.08-2P-AA，未返回供应商编号。面板把 C474952 单独列为模板候选。点击定位后回读选中集，命中 J8 的原生图元 ID。
- **面板回归**　用客户端读出的测试板数据在独立浏览器执行扩展包中的原始面板。文件选择、保存回调用本地测试替身。核对 CAN 错针与恢复、[换座预览](validation/extension_swap.png)、跨文档失效、手焊调整、四路及规划。测试用例不依赖任何私有板图。复跑时也可用内置模板构造输入。
- **文件检查**　用读板数据逐项核对当前板导出的 32 个端子脚、板端型号与料号。再解压面板测试生成的三套工程，核对双路各 32 脚和四路 44 脚。J8 单独换座时，J7 原料号保留，J8 料号与型号为空，SMT / 手焊 / 外接为 30 / 11 / 6。三个插座全换且将 C1 单独分给手焊，双路为 29 / 12 / 6，四路为 31 / 14 / 8。客户端保存对话框尚未实测。
- **嘉立创格式检查**　三套导出工程共 8 个配置、图页和 PCB 文件通过 `lceda-pro format validate`，0 错误、0 警告。每份文件有 1 条 `REF_UNVERIFIABLE` 信息，提示单个文件无法核对工程内的其他文档。回读脚本另从 `.eprj3` 索引核对板、原理图、图页和 PCB 标识及归属，均相符。本次未重跑原生 DRC。
- **分开记录**　客户端安装测试包与仓库可复现包使用同一版扩展入口和面板。仓库包从当前体验包重新打包，原生模板的生成时间等字段可能不同。仓库包为 2,301,164 字节，SHA-256 为 `400ce2611b10ff0af26ad9e6c37b165d3cc16c89f584480a0549df7b5eeb8c73`。

仓库根目录执行以下命令。检查和重打包只需 Python 3.10+ 标准库，使用已发布的试用包作为模板来源。构建目标必须是新路径。浏览器回归需要本地 Edge 和 playwright-core，可通过 NODE_PATH 指定安装位置。

~~~powershell
python extension_build.py --check docs/validation/robopower.eext
python extension_build.py out/robopower.eext
node --test --test-concurrency=1 tests/sockets.cjs tests/board_reader.cjs tests/review_core.cjs tests/trace_review.cjs
node tests/extension_walk.cjs docs/validation/robopower.eext
~~~

如需复跑上述嘉立创格式检查，在执行最后一条命令前设置 `$env:ROBO_CHECK_FORMAT = "1"`，并确保 `lceda-pro` 在 PATH 中或已指定 `LCEDA_EXE`。该检查只处理临时副本，不打开编辑窗口。

## 实现依据

- [嘉立创官方扩展 SDK](https://github.com/easyeda/easyeda-api-sdk) 的配置项、菜单、入口导出名和压缩包结构。打包脚本仅收录清单、入口、图标、内联面板与 16 个原生模板。
- [官方扩展 API 技能](https://github.com/easyeda/easyeda-api-skill) 的内联窗口说明与 API 参考。本机用 `lceda-pro doc api` 核对 4.1.128 的实际接口。扩展内通过 `eda` 对象访问当前文档、器件、选择、缩放和文件保存。
- 代码由本仓库的工作台规则、线束检查和新增扩展适配组成。开发与验证使用 Codex，运行时无需模型。
