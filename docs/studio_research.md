# 机器人改板工作台 · 公开参考与设计取舍

#嘉立创EDA AI生态热身赛

2026-12-19 UTC。从原立项的两个实际问题出发，改插座会不会影响已有线束，换物料后设计值是否还匹配。设计目标是允许用户在自己的板图上定位问题，并保留检查依据。公开资料只用于比较交互和交付方式，没有移植这些项目的代码、模型、图像或视频。

|一手资料|借鉴点|RoboPower 要验证的操作|
|---|---|---|
|[嘉立创活动说明](https://activity.jlc-bbs.com/activity-detail/26120400562)|真实过程、可复现用例、异常处理和演示|从 Git 快照运行，公开命令、预期和失败样本|
|[小智学长的嵌入式工具介绍](https://www.bilibili.com/list/383943678/?bvid=BV1aCocBwELg&oid=116432604044103) 和 [项目教程目录](https://www.bilibili.com/video/BV1iu411b7WE/)|一次走完任务、保留分步入口|先用一个真实导出工程做错针检查，再允许上传自己的文件。依据公开简介和章节信息，未逐帧观看|
|[EasyECO](https://github.com/xu2007yj/easyeco)|将改版前后和复验过程放在一起|显示增加、减少、换座、改脚和需人工确认的项目，保留原件|
|[InteractiveHtmlBom](https://github.com/openscopeproject/InteractiveHtmlBom)|清单与板图互相定位、按网络查找|在分单时按料号或位号搜索，在板面找到同料器件|
|[WireViz](https://github.com/wireviz/WireViz)|把连接器两端和各根线按脚号画出来|显示板端、线束和设备端的对应关系，区分功能顺序与物理朝向|
|[KiCad-Diff](https://github.com/Gasman2014/KiCad-Diff) 和 [kicadiff](https://github.com/sksat/kicadiff)|让几何变化与结构化差异相互印证|只读比较两份板图，明确哪些焊盘的网络或孔位发生变化|

RoboPower 仍是工具生态项目。公开介绍中的实测次数、成绩和兼容性属于各自项目。这里不据此推断赛事名次。用户文件只作本地复核，源工程不自动修改，不把检查结果等同于硬件安全结论。
