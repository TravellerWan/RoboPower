# RoboPower · D3K2 验收表

#嘉立创EDA AI生态热身赛

2026-12-20 UTC。[嘉立创扩展](robopower.eext) · [扩展实测](../extension.md) · [免安装体验包](RoboPower_D3K2_try.zip) · [操作演示](d3k2_demo.mp4) · [视频字幕](d3k2_zh.srt) · [过程与局限](../d3k2_log.md) · [回到首页](../../README.md)

## 三分钟核对

在嘉立创“高级 → 扩展管理器”导入 `robopower.eext`。打开 PCB，从 RoboPower 进入“分电板助手”。[菜单位置](v021_native_menu.png) · [24 秒面板演示](v02_tour.gif) · [v0.2.2 安装和验收进度](../extension.md#验证记录)

也可解压体验包，双击 `RoboPower_D3K2.html`。在“分电板设计”中换座后直接下载工程，在“已有板复核”导出检查记录。[上手说明](../trial_start.txt) · [换座复盘](../retrospective.md)。视频记录早期界面。

|用例|输入与预期|本次实际结果|
|---|---|---|
|A 双路|[默认 7S](../../examples/rev_d.json)，需两路电机、8 个电机脚、原生板图及三份清单|47 位号、118 脚、26 网。贴片 30，手焊 11，外接 6。默认双路通过原生重铺前后网表、DRC 和飞线检查|
|B 四路|[四路样例](../../examples/quad_d3.json)，原有引脚网络保留，新增两路|53 位号、136 脚、16 个电机脚，新增 J5、J6、F3、F4、D7、D8。无四路 PCB。[改版结果](d3k2_quad.png)|
|C 越界恢复|双路每路 2.8 A，超过 4.5 A 时应拦截。改回每路 1.5 A，控制板 0.45 A|5.6 A 被拒，3 A 恢复生成。另测 20 V 电机欠压，控制板辅助供电独立|
|D 换座和分单|只换 J8，再单独将 C1 改手焊|[两套孔位叠加](d3k2_socket.png)，5.08 → 2.50 mm，原 118 脚未改网。贴片 29、手焊 12、外接 6。八套板座组合做离线检查|
|E 混合支路|[24 V、8 A、预留 1.5 A](../../examples/mixed_robot.json)，四路分别填 2.2、2.2、0.35、0.25 A|可用 6.5 A，需求 5 A。第二路改为 5 A 提示超额 1.3 A。只输出规划|
|F 逐针核线|在 J3 导入 [对调表](../../examples/can_flipped.csv)，再恢复[手写样例](../../examples/harness.json)|[识别 3、4 脚交叉](d3k2_wire.png)，冲突 2 → 0。软件基线未用实物验证|
|G 料号核对|搜索 C28233，导入 [错料表](../../examples/bom_conflict.csv)，撤下后复查|[同料高亮和三项冲突](d3k2_bom.png)，C1 的容值、额定电压、封装不匹配。未将错料写入生产清单|
|H 外部板|顺次打开体验包的 compare/A_default.epcb2 与 B_J8_XH.epcb2，在布线检查选择 R8、U2|读出 47 位号，1 项换座，保留原网络，追踪到两条取样线。用户文件只读，不比较完整铜面|
|I 盘外并线|在开尔文窗口虚拟去掉 R8.1，故意加红线再恢复|24 与 32 像素/mm 的切除后结果均为断、通、断。[基线](d3k2_cut.json) · [旁路](d3k2_fault.json) · [对照图](d3k2_bypass.png)|
|J 转角复查|双路在设计检查查看走线转角，分别换装三组控制插座|8 种组合、每种 325 段，焊盘、过孔及分支纳入统计，最小夹角 108.43°。[检查数据](d3k2_angles.json)|
|K 损坏数据|删走线或地铜，故意制造无效孔位引用、网络重叠、错误 H/L、错配的模板或丢失的文件|对应检查拒绝通过。跳过的对象、未核实的物料和硬件状态保留明确说明|

[演示里首次导出的异常记录](d3k_before.json) 与 [恢复并扩路后的记录](d3k_after.json) 摘自两份复核 ZIP。这两份记录保留核线历史、改版差异与数量变化，均未执行硬件放行。它们与 D3 和 D3K2 两种布线版本的 [对照数据](d3k2_comparison.json) 分开保存。

## 从下载文件开始

在源码仓库根目录运行。第一条命令只用 Python 3.10+ 标准库，读取体验包并核对 16 个内嵌工程、清单、A/B 板图和摘要。其余命令安装工作台依赖，按 A 至 E 的次序实际生成和检查临时工程。

~~~powershell
python trial_package.py --check docs/validation/RoboPower_D3K2_try.zip
python -m pip install --cache-dir .cache/pip --target .cache/deps -r requirements_studio.txt
$env:PYTHONPATH = "$PWD\.cache\deps"
python replay.py
~~~

2026-12-20 精简后的体验包共 8,226,055 字节，SHA-256 为 `e565184c94b07ebf9b6c278399bcdfef8926dc63a6866c6f262c9e6c577887c9`。重新构建会写入新的时间字段，整包摘要会不同。`replay.py` 比对默认双路、J8 换座、四路的原生文件，另测电流越界、恢复、欠压、混合支路及原始文件未改动。临时工程位于仓库 .cache 子目录，完成后自行清理。

## 保留输出并复跑测试

在新目录中操作。以下为完整依赖安装方案，包含铜形成像和电阻计算模块。生成的工程保留在 out，目录名需尚未占用。

~~~powershell
python -m pip install --cache-dir .cache/pip --target .cache/check_deps -r requirements.txt
$env:PYTHONPATH = "$PWD\.cache\check_deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
python -m unittest -q
python draft.py out/case_a
python draft.py out/case_a --check
python draft.py out/case_b --spec examples/quad_d3.json
python draft.py out/case_e --spec examples/mixed_robot.json
python studio.py --offline out/portable.html
python trial_package.py out/try.zip
~~~

D3K2 共通过 109 项 Python 测试，含扩展包、段内交叉、过孔落点和钝角分支的回归检查。单独运行下列 Node.js 测试时需要先生成 case_a，设置 ROBO_TEST_PCB 后包括真实板图交叉核对与插座切换，共 30 项通过。使用安装了 Node.js 和 Edge 的 Windows 环境，Playwright Core 只用于浏览器测试。

~~~powershell
python extension_build.py --check docs/validation/robopower.eext
$env:ROBO_TEST_PCB = "$PWD\out\case_a\project\pcb\RoboPower_Dual.epcb2"
node --test --test-concurrency=1 tests/assist.cjs tests/sockets.cjs tests/board_reader.cjs tests/review_core.cjs tests/trace_review.cjs
npm install --prefix .cache/browser --cache .cache/npm --no-audit --no-fund playwright-core@1.55.0
$env:NODE_PATH = "$PWD\.cache\browser\node_modules"
node tests/extension_walk.cjs docs/validation/robopower.eext
node tests/studio_walk.cjs out/portable.html
node tests/review_walk.cjs out/portable.html
~~~

v0.2 扩展面板回归覆盖跟随选中、搜索、手填与粘贴、错位号确认、拖入文件、深浅色、换座撤销、装配分组和切换文档。测试从 `robopower.eext` 加载菜单、面板和模板，用模拟文件接口导出并回读设备端空表、当前板接线表、三套工程与一份接线规划。面板宽度覆盖 320、360、390、460 和 768 像素。[客户端实测范围](../extension.md) 单独记录。

最后两份浏览器脚本也可将文件名换成本机工作台的 http 回环地址。独立测试浏览器会在 .cache/qa 中写入截图和下载样本。已测本地服务版和单文件版，包括错线、错料、外部板只读、换座分单、四路、通用规划和下载恢复。覆盖宽度 1440、1366、1100、920、768、390、360 像素，其中 768 用于改板复核页面。实操演示中下载的 J8 换座工程与同参数的本机生成结果，在去除文档头和索引的生成时间字段后相同。

## 可选的专业版复核

需要安装嘉立创 EDA 专业版并使 lceda-pro 可从 PATH 调用，或把 LCEDA_EXE 设为程序路径。`python native_d3.py out/case_a` 仅运行源格式校验。使用 `python native_d3.py out/case_a --window` 会在独立普通窗口打开副本，重铺铜并执行原生 DRC，完成后保留窗口。请在没有其他工程编辑冲突时运行。

以下两条命令在原生导出成功后使用。将变量值换为控制台打印的复核目录，里面应有 exports 子目录、Gerber 和 IPC。脚本只操作内存铜图和新的报告文件。

~~~powershell
$review = "这里填入本次原生复核目录"
python kelvin_gerber.py $review out/case_a --output out/cut.json
python kelvin_fault.py $review out/case_a out/fault.json
~~~

[原生网表与 DRC](d3k2_native.json) · [两版布局](d3k2_layout.json) · [双面实铜](d3k2_gerber.png) · [地铜分布](d3k2_coverage.json) · [24 像素/mm](d3k2_gerber_24.json) · [32 像素/mm](d3k2_gerber_32.json) · [显示偏好和实测限制](../d3k2_log.md)

## 历史版本 D3

D3 的验证记录对应旧模板，87 个泪滴等旧版数量不适用于 D3K2。[原生记录](d3_native.json) · [旧版演示](d3_demo.mp4) · [开发过程](../d3_log.md) · [旧版比较数据](d3_comparison.json)

<details>
<summary>展开 D3 原始验收表和历史复现命令</summary>

### D3 目标验收表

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

### 本地复跑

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

### 浏览器回归

安装 playwright-core 后设置环境变量 EDGE_EXE 指向现有浏览器程序，执行以下命令。测试只在独立浏览器进程的本地页面运行，临时捕获与下载均进入 .cache/qa。

~~~powershell
npm install --prefix .cache/browser --cache .cache/npm --no-audit --no-fund playwright-core@1.55.0
$env:NODE_PATH = "$PWD\.cache\browser\node_modules"
node tests/studio_walk.cjs out/portable.html
~~~

本次在本地服务版与单文件版均跑过六步演示、接口标注、查脚位、切层、关闭泪滴和铺铜显示、换座、物料改组、超限恢复、导入参数、四路和混合支路导出。覆盖 1440、1366、1100、920、390、360 像素宽度。对照定制 ZIP 与相同配置的 Python 生成结果时，只忽略原生文档和工程索引的 version 与 updateTime 字段，其他几何、网表和器件数据一致。单文件定制包省去部分保护与清单复核报告。

</details>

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
