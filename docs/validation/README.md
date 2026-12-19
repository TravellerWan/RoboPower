# RoboPower 目标验收表

#嘉立创EDA AI生态热身赛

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
