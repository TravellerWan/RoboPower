if (!await eda.dmt_Project.waitForReady()) throw Error("工程未就绪")
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo()
if (pcbs.length !== 1) throw Error("只接受单 PCB")
const tab = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid)
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab,18000) ||
    !await eda.dmt_EditorControl.activateDocument(tab)) throw Error("PCB 未就绪")
const boundaries = await eda.pcb_PrimitivePour.getAll()
if (boundaries.length !== 2) throw Error("预期上下层各一个覆铜边框")
const solids = await eda.pcb_PrimitivePour.rebuildAllCopperRegions()
if (solids.length !== 2) throw Error("未生成两层有效填充")
const drc = await eda.pcb_Drc.checkDetailed()
if (drc.state !== "passed" || drc.totalCount || drc.failedItems) throw Error(JSON.stringify(drc).slice(0,600))
if (!await eda.pcb_Document.save()) throw Error("保存 PCB 失败")
return {count:solids.length, drc}
