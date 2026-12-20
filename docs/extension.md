# RoboPower · 嘉立创 EDA 专业版扩展 v0.2.0

2026-12-20 · 热身赛工具生态赛道 · [扩展包](validation/robopower.eext) · [24 秒操作演示](validation/v02_tour.gif) · [首页](../README.md)

## 第一次打开

1. 在“高级 → 扩展管理器 → 导入”选择 `robopower.eext`。勾选“显示在顶部菜单”。扩展不依赖外部网络、后台服务或模型。
2. 打开 PCB，从 **RoboPower → 分电板助手** 进入。窄窗口可以展开“高级”旁边的 [小箭头](validation/extension_menu.png)。
3. **当前 PCB** 显示板上读到的数据。**模板设计** 用于另存工程。未打开 PCB 时可直接从模板开始。右上角月亮或太阳切换外观，环形箭头重新读板。

| 选 J8 后看脚序 | 试换 XH 2.50 |
|---|---|
| ![选中 J8，查看脚号和型号](validation/v02_home.png) | ![预览脚序、候选料号和撤销入口](validation/v02_socket.png) |

## 核对自己的线束

- **找到接口**　点电池、CAN、电机或 5 V，或按 `/` 搜位号、网名、型号和功能。上下键选中，回车确认。点击“定位”让嘉立创选中并缩放。提供选中事件的环境会显示“跟随选中”开关。没有事件时用刷新按钮。
- **手填或粘贴**　选“核对线束”，按板端脚号填设备信号。回车跳到下一脚。也可以从第一格粘贴一列，填满后自动核对。手填内容只在本次浮窗的同板会话中保留，最多 24 个器件。返回不会写回板图。
- **拖入或导入**　可在当前板或核线页拖入一份 UTF-8 CSV 或 JSON，也可点“导入线束表”。文件位号和当前接口不一致时，只有确认后才换接口。点“下载空表”取得设备端模板。每份只含一个接口，最多 32 脚、128 KB。重复焊盘号需人工核对。
- **第一遍练习**　双路示例板点“电机 1 → 试查 CAN 反接”，再点“演示正确接法”。用 [错针 CSV](../examples/can_flipped.csv) 和 [逐脚 JSON](../examples/can_j3.json) 也可复现 2 处冲突到 0 处的变化。[手填结果](validation/v02_manual.png) 与实物验证分开记录。

| 表头 | 填写内容 | J3 第三脚举例 |
|---|---|---|
| `ref` | 板端位号 | J3 |
| `device_pin` | 设备脚号 | 3 |
| `device_signal` | 设备信号 | CAN_L |
| `board_pin` | 接到的板端脚号 | 3 |

设备端信号必须独立核实。“导出接线表”只列当前板的脚号、网名、型号和料号，不会推断设备端定义。识别常用 J、P、CN、X、JP、CON 和 F 加数字的位号，也会包括当前选中的其他带编号焊盘的器件。无编号孔不计入。仅识别双路模板后，J3、J4 才兼容旧工作台的 `MOTOR_4P` 简写。陌生板保留原始网名。

## 换座与分单

1. 双路板点 **5 V → XH 2.50** 查看 J8 差异，可直接撤销或另存。要一起改 J7、J10，点“查看全部改动”。[模板页](validation/v02_template.png) 会保留已选座子。双路、四路各有 8 种组合，四路只有原理图。
2. 在“供电预算”填输入电压、单路电机电流和 5 V 负载。模板采用 7S、3 Ah、10 A 整包示例，电池端为 XT60 母头。电机合计 4.5 A、5 V 输出 0.60 A 是筛查条件。[超额提示](validation/v02_limit.png) 会禁用工程另存。通用规划按相同电流分路，允许导出带缺口的规划。
3. 点装配行，搜 C1 或 C28233。点 C1 右侧的 SMT 即可分给手焊，再点可改回。直插件和外接件保持原分组。更换整套生产方式会重新分组。[分组示例](validation/v02_parts.png)
4. 解压另存的 ZIP，在嘉立创中打开 `project` 下的 `.eprj3`。接线见 `wiring.csv`，换座差异见 `socket_changes.csv`，SMT、手焊、外接分别见 `smt_bom.csv`、`hand_assembly.csv`、`external_harness.csv`。检查候选料用 `production_review.csv`。离线工作台可以导入 `design_spec.json`。

**另存只使用内置模板**。模板识别只比对编号脚、网名和三个控制插座封装。不会复制任意板的改线、额外器件或参数，不覆盖当前板。换座后须按实物图纸确认插头方向与封装，重铺铜并运行原生 DRC。未做实物放行。

## 验证记录

- **v0.2.0 面板回归**　从交付包提取菜单、面板与模板，分别用内置数据和嘉立创实际返回的样例板数据在 Edge 运行。编辑器事件、选择、定位和文件接口由测试代码提供。跟随与暂停、键盘搜索、手填、粘贴、拖入、异位号确认、错针恢复、深浅色、切板失效和监听释放已覆盖。宽度测试包括 320、360、390、460 和 768 像素。本文中的动图和 v0.2 面板图片来自这组测试。
- **v0.2.0 输出**　读回 32 个板端脚、J3 空表、三份模板工程和一份规划。双路分别核对 32 个端子脚，四路 44 个。J8 单独换座时，J7 保留 C474952，J8 新料号和型号留空，贴片 / 手焊 / 外接为 30 / 11 / 6。三个插座全换并将 C1 分给手焊，双路为 29 / 12 / 6，四路为 31 / 14 / 8。
- **格式检查**　三份输出共 8 个配置、图页和 PCB 文件通过嘉立创 `format validate`，0 错误、0 警告。每份文件有 1 条 `REF_UNVERIFIABLE` 信息，提示单文件检查不含外部文档。脚本另从工程索引核对板、原理图、图页和 PCB 归属，均相符。本轮没有重新运行原生 DRC。
- **历史客户端基线**　v0.1.0 在专业版 4.1.128 半离线模式用普通窗口导入、启用并打开 [实际浮窗](validation/extension_native.png)。双路测试副本读到 47 个位号、118 个编号脚。定位 J8 后回读选中图元一致。J8 返回型号 KF128-5.08-2P-AA，未返回供应商编号，面板另列模板候选 C474952。该记录只针对旧版。
- **版本摘要**　v0.2.0 扩展包 2,316,306 字节，SHA-256 为 `62ff2328f20c3c072f07724f469d8a2dddb09927bf79ce2c747c2a60106c8042`。

## 复现

在仓库根目录执行。检查和重打包只需 Python 3.10+ 标准库，使用已发布的试用包作为模板来源，输出目标须为新文件。完整测试依赖与真实板图环境变量见 [验收表](validation/README.md)。浏览器回归需要 Edge 和 playwright-core，可通过 NODE_PATH 指定安装位置。

~~~powershell
python extension_build.py --check docs/validation/robopower.eext
python extension_build.py out/robopower.eext
node --test --test-concurrency=1 tests/assist.cjs tests/sockets.cjs tests/board_reader.cjs tests/review_core.cjs tests/trace_review.cjs
node tests/extension_walk.cjs docs/validation/robopower.eext
~~~

需要同时做嘉立创格式检查时，在最后一条命令前设置 `$env:ROBO_CHECK_FORMAT = "1"`，并确保 `lceda-pro` 在 PATH 中或已指定 `LCEDA_EXE`。只校验临时副本，不打开编辑窗口。

## 实现依据

- [嘉立创官方扩展 SDK](https://github.com/easyeda/easyeda-api-sdk) 的清单、菜单、入口导出名和压缩包结构。
- [官方扩展 API 技能](https://github.com/easyeda/easyeda-api-skill) 的内联窗口说明与接口参考。用本机 `lceda-pro doc api` 核对 4.1.128 的文档、选中、图元、缩放、事件和文件接口。
- 代码由本仓库的工作台规则、线束检查和新增扩展适配组成。开发与验证使用 Codex，运行时无需模型。
