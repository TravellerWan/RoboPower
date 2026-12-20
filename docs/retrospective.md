# 热身赛复盘｜换一个插座，哪几份资料要跟着改

2026-12-20 · #嘉立创EDA AI生态热身赛 · [工作台](../README.md) · [验收表](validation/README.md)

**看图能确认孔位变了，还得知道采购单上哪个料号要撤，线束端要查哪一头。** 这轮最有用的对照，是把双路分电板上给控制板供电的 J8 换成小间距插座。其他参数保持相同。

## 只改 J8，哪些变化有依据

使用提交 `2c09545` 的[体验包](validation/RoboPower_D3K2_try.zip)，对照默认双路和仅 J8 换座的两份内嵌工程。解压后可直接比较 `compare/A_default.epcb2` 和 `compare/B_J8_XH.epcb2`。查看表格时分别从工作台下载默认工程和换座工程。

| 要回答的问题 | 实际读到的结果 | 去哪里复核 |
|---|---|---|
| 板上改了哪里 | J8 孔距 5.08 mm → 2.50 mm。47 个位号的装配记录中只有 J8 变化 | [孔位叠图](validation/d3k2_socket.png)、两份工程的 `production_review.csv` |
| 电气脚序变了吗 | 118 个电气脚的网络保持不变。J8.1 仍为 CTRL5，J8.2 仍为 GND | `interfaces.csv`、[原生文件对照脚本](../replay.py) |
| 采购和装配要改什么 | J8 仍手焊。旧候选 C474952 被撤下，新型号留空，XH 封装和模型待核。贴片清单未变 | `hand_assembly.csv`、`parts.csv`、`smt_bom.csv` |
| 原线束能否沿用 | 设备端定义未变，板端座已换。配对插头、方向和线束实物未确认，不能据此判定兼容 | `design_spec.json` 中的 `connector_plan.control_5v`、`connector_plan.csv` 和独立配对件图纸 |

**早期试用发现的问题**　旧包的 `wiring.csv` 只列电机接线，J8 需要另查 `interfaces.csv`。当前工作台和扩展的 `wiring.csv` 同时列出控制口、电机、CAN、电池和外部保险。旧表仍保留兼容。

## 这轮的取舍

- **保留** 由同一份参数生成可编辑工程、接口表和分工清单。核线时另用独立依据。保留[错针](../examples/can_flipped.csv)、[错料](../examples/bom_conflict.csv)以及恢复样例，防止正常样例掩盖漏检。
- **减少** 重复建设的视图。PCB 编辑、2D、3D 和完整 DRC 交给嘉立创 EDA。网页继续承担离线试用、差异说明和回归验证。模型缺失要回到元件和封装绑定核查。
- **已做的下一步** [专业版扩展 v0.1.0](extension.md) 直接读测试副本，J8 能从面板定位到原生图元。换座前后脚序与采购提醒合在一处。还没有对不同用户、不同板型做节时统计。

## 本次复跑

在仓库根目录执行。第一条只需 Python 标准库。复跑工程需安装工作台依赖，最后一条使用 Node.js 内置测试功能。

~~~powershell
python trial_package.py --check docs/validation/RoboPower_D3K2_try.zip
python -m pip install --cache-dir .cache/pip --target .cache/deps -r requirements_studio.txt
$env:PYTHONPATH = "$PWD\.cache\deps"
python replay.py
node --test --test-concurrency=1 tests/review_core.cjs
~~~

本次使用 Python 3.12.4、Shapely 2.1.2、Node.js 24.15.0，复用已有依赖。16 份预置工程及对照板通过包校验。A 至 E 五个离线案例和 7 项核线、查料及差异测试通过。J8 装配行和各表变化另行对读。J3 错线与 C1 错料是两个独立反例，均非换座导致。

未重跑原生 DRC，未验证实物。已记录的[默认板原生结果](validation/d3k2_native.json)只对应默认板。四路样例交付原理图和清单，未生成四路 PCB。
