if (!await eda.dmt_Project.waitForReady()) throw Error("工程未就绪")
async function show_one(docs) {
  if (docs.length !== 1) throw Error("预期单个文档")
  const tab = await eda.dmt_EditorControl.openDocument(docs[0].uuid)
  if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab,15000) ||
      !await eda.dmt_EditorControl.activateDocument(tab)) throw Error("激活失败")
}
await show_one(await eda.dmt_Schematic.getAllSchematicPagesInfo())
const sch_net = await eda.sch_Netlist.getNetlist("Protel2")
const sch_drc = await eda.sch_Drc.check(true,false,true)
await show_one(await eda.dmt_Pcb.getAllPcbsInfo())
const boundaries = await eda.pcb_PrimitivePour.getAll()
const fills = await eda.pcb_PrimitivePoured.getAll()
const ratlines = await eda.pcb_Document.getRatlines()
const copper = {boundaries:boundaries.length, fills:fills.length,
  ratlines:ratlines.total ?? ratlines.items.length, more:ratlines.hasMore}
const pcb_net = await eda.pcb_Net.getNetlist("Protel2")
const pcb_drc = await eda.pcb_Drc.checkDetailed()
const components = await eda.pcb_PrimitiveComponent.getAll()
const models = Object.fromEntries(components.map(c => [c.getState_Designator(),c.getState_Model3D()]))
return {copper,sch_net,sch_drc,pcb_net,pcb_drc,models}
