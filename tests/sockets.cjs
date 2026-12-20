"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {diff}=require("../studio/sockets.js");
const board=require("../extension/board.js");
const review=require("../studio/review_core.js");
const refs=["J8","J10","J7"];
const base={
  pins:{J8:["CTRL5","GND"],J7:["ADC_OUT","GND"],J10:["EN_IN","FAULT_N","GND"]},
  compact:[],footprints:{J8:"a",J10:"b",J7:"a"},
  rows:refs.map(ref=>({ref,package:"KF",supplier_part:ref==="J10"?"C474953":"C474952",manufacturer_part:"KF"}))
};
test("插座差异只影响指定位号，当前和默认可互换",()=>{
  for(let mask=0;mask<8;mask++) {
    const variant=structuredClone(base);
    variant.compact=refs.filter((r,i)=>mask&(1<<i));
    for(const row of variant.rows.filter(r=>variant.compact.includes(r.ref))) {
      Object.assign(row,{package:"XH",supplier_part:"",manufacturer_part:""});
    }
    const rows=diff(base,variant,refs);
    assert.deepEqual(rows.map(r=>r.ref),variant.compact);
    for(const row of rows) {
      assert.match(row.sourcing,/撤下 C47495[23] · 新料号待核/);
      assert.equal(row.pinState,"不变");
    }
    for(const row of diff(variant,base,refs)) assert.match(row.sourcing,/候选 C47495[23]/);
  }
});
test("脚序、料号遗留与空网络各自报告",()=>{
  const changed=structuredClone(base);
  changed.compact.push("J8");
  changed.pins.J8.reverse();
  changed.pins.J7[1]="";
  const [first,last]=diff(base,changed,refs);
  assert.match(first.sourcing,/仍用 C474952/);
  assert.equal(first.pinState,"有变");
  assert.equal(last.pinState,"待核");
});
function mock(ref,selected=false) {
  return {
    getState_Designator:()=>ref,getState_PrimitiveId:()=>"id"+ref,
    getState_Pads:()=>[...(base.pins[ref]||["RAW","GND"]).map((net,i)=>({padNumber:String(i+1),net})),{padNumber:"",net:""}].reverse(),
    getState_SupplierId:()=>undefined,getState_ManufacturerId:()=>selected?"=A1":"P",
    getState_Footprint:()=>({uuid:base.footprints[ref]})
  };
}
test("按板端脚号排序并保留缺失料号，不把无编号孔当电气脚",()=>{
  const current=board.snapshot(refs.map(ref=>mock(ref)),[],review);
  assert.equal(current.unnumbered,3);
  assert.deepEqual(current.byRef.get("J8").pins,[{no:"1",net:"CTRL5"},{no:"2",net:"GND"}]);
  const data={cases:{"2000":base},roles:refs};
  assert.equal(board.identify(current,data),"2000");
  current.byRef.get("J8").footprint="other";
  assert.equal(board.identify(current,data),"");
  current.byRef.get("J8").footprint="a";
  current.byRef.get("J8").pins[0].net="VBUS";
  assert.equal(board.identify(current,data),"");
  assert.equal(current.byRef.get("J8").code,"");
});
test("非标准位号选中后可读，线束导出将公式状文本转义",()=>{
  const current=board.snapshot([mock("A13",true),mock("B7")],["idA13"],review);
  assert.equal(current.selected,"A13");
  assert.equal(current.ports.length,1);
  assert.equal(board.wiring(current)[1][3],"'=A1");
  assert.equal(board.forCable(current.ports[0],false).pins[0].role,undefined);
});
test("读取途中切换文档，中止使用旧快照",async()=>{
  let visits=0;
  const api={dmt_SelectControl:{getCurrentDocumentInfo:async()=>({documentType:3,tabId:"t",uuid:String(++visits)})},
    pcb_PrimitiveComponent:{getAll:async()=>[mock("J8")]},
    pcb_SelectControl:{getAllSelectedPrimitives_PrimitiveId:async()=>[]}};
  await assert.rejects(board.read(api,3,review),/切换文档/);
  assert.equal(await board.read(api,7,review),null);
});
test("同一文档上的网络改变也需重读",async()=>{
  const part=mock("J8");
  const api={dmt_SelectControl:{getCurrentDocumentInfo:async()=>({documentType:3,tabId:"t",uuid:"id"})},
    pcb_PrimitiveComponent:{getAll:async()=>[part]},
    pcb_SelectControl:{getAllSelectedPrimitives_PrimitiveId:async()=>[]}};
  const snapshot=await board.read(api,3,review);
  await board.requireCurrent(api,snapshot,3,review);
  part.getState_Pads=()=>[{padNumber:"1",net:"VBUS"}];
  await assert.rejects(board.requireCurrent(api,snapshot,3,review),/已变化/);
});
