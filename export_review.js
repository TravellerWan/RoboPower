if (!await eda.dmt_Project.waitForReady()) throw Error("工程未就绪")
const docs = EXPORT_SCH ? await eda.dmt_Schematic.getAllSchematicPagesInfo() :
  await eda.dmt_Pcb.getAllPcbsInfo()
if (docs.length !== 1) throw Error("只允许单板单页副本")
const tab = await eda.dmt_EditorControl.openDocument(docs[0].uuid)
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab,18000) ||
    !await eda.dmt_EditorControl.activateDocument(tab)) throw Error("激活文档失败")
const m = eda.pcb_ManufactureData
const s = eda.sch_ManufactureData
const elements = ["Component Model","Silkscreen","Wire In Signal Layer","Via"]
const actions = {
  gerber: () => m.getGerberFile("dual", false, "mm"),
  bom: () => m.getBomFile("bom", "csv"),
  bom_excel: () => m.getBomFile("bom", "xlsx"),
  placement: () => m.getPickAndPlaceFile("placement", "csv", "mm"),
  placement_excel: () => m.getPickAndPlaceFile("placement", "xlsx", "mm"),
  schematic: () => s.getPngFile("schematic", {width:3200}),
  schematic_svg: () => s.getSvgFile("schematic"),
  pcb: () => m.getPdfFile("board"),
  board_step: () => m.get3DFile("board", "step", elements, "Parts", false),
  assembly: () => m.get3DFile("board", "obj", elements, "Parts", false),
  ipc356: () => m.getIpcD356AFile("ipc356"),
  dxf: () => m.getDxfFile("board"),
  odb: () => m.getOpenDatabaseDoublePlusFile("odb"),
  probe: () => m.getFlyingProbeTestFile("probe")
}
const file = await actions[EXPORT_KIND]()
if (!file || !file.size) throw Error("编辑器未导出有效文件")
let compressed = false
let chunks = []
if (file.size > 4000000 && typeof CompressionStream !== "undefined") {
  const reader = file.stream().pipeThrough(new CompressionStream("gzip")).getReader()
  while (true) {
    const {value, done} = await reader.read()
    if (done) break
    chunks.push(value)
  }
  compressed = true
} else {
  chunks = [new Uint8Array(await file.arrayBuffer())]
}
let raw = ""
for (const bytes of chunks) {
  for (let i=0; i<bytes.length; i+=4096) {
    raw += String.fromCharCode(...bytes.subarray(i,i+4096))
  }
}
return {size:file.size, name:file.name, compressed, data:btoa(raw)}
