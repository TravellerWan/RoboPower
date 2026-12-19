const ready = await eda.dmt_Project.waitForReady()
if (!ready) throw Error("工程未就绪")
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo()
if (pages.length !== 1) throw Error("只支持单页示例")
const tab = await eda.dmt_EditorControl.openDocument(pages[0].uuid)
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab,15000) ||
    !await eda.dmt_EditorControl.activateDocument(tab)) throw Error("打开原理图失败")
await eda.dmt_EditorControl.zoomToAllPrimitives(tab)
const net = await eda.sch_Netlist.getNetlist("Protel2")
const drc = await eda.sch_Drc.check(true,false,true)
async function encode(file) {
  if (!file) throw Error("导出失败")
  const bytes = new Uint8Array(await file.arrayBuffer())
  let data = ""
  for (let i=0; i<bytes.length; i+=4096) data += String.fromCharCode(...bytes.subarray(i,i+4096))
  return btoa(data)
}
const bom = await encode(await eda.sch_ManufactureData.getBomFile("review","csv"))
const png = await encode(await eda.sch_ManufactureData.getPngFile("review",{width:2400}))
return {net,drc,bom,png}
