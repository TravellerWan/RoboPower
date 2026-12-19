# RoboPower · D3 目标验收表

#嘉立创EDA AI生态热身赛

本页记录 2026-12-19 UTC 的开发验证。以默认双路工程的 26 个网络为当前基线。页面下方保留早期样例结果。

|用例|输入和预期|实得结果|
|---|---|---|
|A · 双路|加载 examples/rev_d.json，要求两路电机、8 个电机脚、原生板图和三份工艺清单|47 个位号、118 个电气脚、26 网。SMT 30，手焊 11，外接 6。默认样例已运行原生网表与 DRC|
|B · 增至四路|沿用 A 的电机脚序，增加两路，输出到新目录|53 个位号，4 个接口共 16 个电机脚。无 PCB。离线回读和导出格式检查通过|
|C · 越界恢复|在双路填入每路 2.8 A，再改回 1.5 A，控制板填 0.45 A|超过 4.5 A 时停用生成。修改后成功导出，未自动放宽保护线|
|D · 换座分单|将 J8 换到 XH，C1 改手焊|孔距由 5.08 变为 2.50 mm，重算走线、泪滴与铜面。贴片清单减一，手焊加一。共八种板座组合均做离线几何测试|
|E · 通用规划|输入 examples/mixed_robot.json，24 V、8 A，预留 1.5 A，四路分别为 2.2、2.2、0.35、0.25 A|可分配 6.5 A，需求 5 A，输出分路任务。把第二路改为 5 A 后提示超额 1.3 A。无电路图|
|F · 破坏样本|删除走线或地铜、错误的孔位引用、误接 H/L、异网重叠、漏加铺铜扩展量|对应校验拒绝通过，未生成硬件放行标记|

## 本地复跑

下列命令在仓库根目录执行。使用未被占用的新目录。完整依赖包含成像和铜阻计算模块。

~~~powershell
python -m pip install --target .cache/deps -r requirements.txt
$env:PYTHONPATH = "$PWD\.cache\deps"
python -m unittest -q
python draft.py out/case_a
python draft.py out/case_a --check
python draft.py out/case_b --spec examples/quad_d3.json
python draft.py out/case_e --spec examples/mixed_robot.json
python studio.py --offline out/portable.html
~~~

原生复核需要匹配的嘉立创专业版和 CLI。确保没有其他项目在编辑，运行 **python native_d3.py out/case_a --window**。仅此操作会打开新的普通窗口，完成后保留验证副本。去掉 --window 只做配置、原理图与 PCB 的源格式校验。

[默认样例的原生检查](d3_native.json) · [24 像素/mm Gerber](d3_gerber_24.json) · [32 像素/mm Gerber](d3_gerber_32.json) · [同工况对照数据](d3_comparison.json) · [操作记录](../d3_log.md)

## 浏览器回归

安装 playwright-core 后设置环境变量 EDGE_EXE 指向现有浏览器程序，执行以下命令。测试只在独立浏览器进程的本地页面运行，临时捕获与下载均进入 .cache/qa。

~~~powershell
npm install --prefix .cache/browser --cache .cache/npm --no-audit --no-fund playwright-core@1.55.0
$env:NODE_PATH = "$PWD\.cache\browser\node_modules"
node tests/studio_walk.cjs out/portable.html
~~~

本次在本地服务版与单文件版均跑过六步演示、接口标注、查脚位、切层、关闭泪滴和铺铜显示、换座、物料改组、超限恢复、导入参数、四路和混合支路导出。覆盖 1440、1366、1100、920、390、360 像素宽度。对照定制 ZIP 与相同配置的 Python 生成结果时，只忽略原生文档和工程索引的 version 与 updateTime 字段，其他几何、网表和器件数据一致。单文件定制包省去部分保护与清单复核报告。

---

## 历史验收记录

以下数量和安装步骤属于早期模板。历史脚本的编辑器启动方式与 D3 有差异。当前版本请使用上方命令。

2026-12-19 在嘉立创 EDA 专业版 4.1.128 上记录。软件验收只覆盖下列样例。测试线序来自独立的手写基线，实物线束待核实。

| 功能 | 复现输入和预期 | 已核对的结果 |
|---|---|---|
| A 双路 | 24 V、两路、共享 CAN，预期 2 个电机接口、8 个端子 | 14 网、62 脚，接线表 8 行，网表及 BOM 一致 |
| B 改版 | 增加两路，预期接口数量增加 2，原映射保留 | 16 网、74 脚，16 个端子，原目录未变 |
| C 异常 | 越界电压、互换 H/L、缺物料证据、超过电流预算 | 越界和误接被拒绝，缺规格进入待核实，8 项本地测试通过 |
| D 满充 | 假定 7S 每节 4.20 V，预期接受 29.4 V | 14 网、62 脚，BOM 及网表一致 |
| E 双路装配 | 重建 PCB，检查原理图和板图的网络及模型引用 | 27 个位号，22 个模型，两份网表均与设计定义一致，原理图和 PCB DRC 均无违规 |

## 在仓库根目录复现

需要 Python 3.10+。核心参数化配置生成使用标准库。完整测试和 Gerber/铜层审查需要仓库根目录 `requirements.txt` 中的依赖。输出目录必须是新目录。

~~~powershell
python -m pip install -r requirements.txt
python -m unittest -v
python robopower.py examples/dual.json out/demo/dual
python robopower.py examples/dual.json out/demo/quad --previous out/demo/dual --branches 4
python robopower.py examples/full_7s.json out/demo/full
~~~

启动桌面专业版，将 LCEDA_EXE 指向本机程序或将 lceda-pro 加入 PATH，再执行回读。首次载入三维模型可能需要联网。

~~~powershell
python verify.py out/demo/dual out/demo/quad out/demo/full
python review_3d.py out/demo/pcb
~~~

[样例记录](../../acceptance.json) · [异常用例](../../test_power.py) · [模型与 DRC](checks.json) · [接线表](wiring.csv) · [电池引线](battery_lead.csv) · [候选清单](parts.csv) · [硬件审查](hardware_review.json)

[原工程文件哈希](source_hashes.json) 仅用于标识此次检查的输入。新生成的时间字段会改变哈希，复查依据为网表、引脚、模型和原生 DRC。3D 预览基于专业版导出的几何，11 个模型只作外形参考，另外 5 个引线孔位不挂模型。自行生成工程可保留完整目录编辑。仓库未打包模型库、个人工程、账号或运行缓存。

现有功能使用本地规则和参数模板，开发过程中使用 AI 辅助编程。尚未验收外部大模型接口、实际硬件负载或外骨骼整机与穿戴安全。
