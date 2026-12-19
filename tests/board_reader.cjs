"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs");
const read=require("../studio/board_reader.js"),R=require("../studio/review_core.js");
function board(angle=90) {
  const entries=[];
  function line(type,id,v) {entries.push(JSON.stringify({type,id})+"||"+JSON.stringify(v)+"|");}
  line("DOCHEAD","",{docType:"FOOTPRINT",uuid:"1234"});
  line("META","",{title:"EXAMPLE"});
  for(const [no,c] of [["2",100],["1",0]]) {
    line("PAD","pad"+no,{num:no,layerId:12,centerX:c,centerY:0,padAngle:0,
      defaultPad:{width:60,height:70,padType:"RECT"},hole:{width:30,height:30}});
  }
  line("DOCHEAD","",{docType:"PCB",uuid:"board"});
  line("COMPONENT","port",{x:500,y:500,layerId:1,angle,attrs:{Name:"PUMP || POWER"}});
  line("ATTR","a",{parentId:"port",key:"Designator",value:"P9"});
  line("ATTR","b",{parentId:"port",key:"Footprint",value:"1234"});
  for(const no of ["1","2"]) line("PAD_NET",JSON.stringify(["PAD_NET","port",no,"pad"+no]),{padNet:no==="1"?"24V":"0V"});
  return entries.join("\r\n");
}
test("陌生板 P9 脚号排序、旋转、原始网名与中心坐标",()=>{
  const b=read(board()),p=b.parts[0];
  assert.equal(p.item,"PUMP || POWER");
  assert.equal(p.ref,"P9");assert.deepEqual(p.pins.map(p=>p.net),["24V","0V"]);
  assert.equal(p.pins[1].x,12.7);assert.equal(p.pins[1].y,15.24);
  assert.equal(p.pins[1].w,1.778);assert.equal(p.pins[1].drill,.762);
  assert.equal(R.delta(b,read(board(0))).changed.length,1);
});
test("拒绝不支持的层、角度、重复记录及截断",()=>{
  for(const source of [board(33),board().replace('"layerId":1,','"layerId":2,'),board()+ "\n"+board(),board().slice(0,-5),board().replace('"num":"2"','"num":"1"')])
    assert.throws(()=>read(source));
});
test("缺少网络时留空并警告",()=>{
  const b=read(board().split("\r\n").slice(0,-1).join("\n"));
  assert.equal(b.parts[0].pins[1].net,"");assert.match(b.warnings[0],/PAD_NET/);
});
if(process.env.ROBO_TEST_PCB) test("从原生 D3K2 副本读取元件、电气引脚、地孔和机械孔",()=>{
  const s=fs.readFileSync(process.env.ROBO_TEST_PCB,"utf8"),b=read(s);
  assert.equal(b.parts.length,47);assert.equal(b.parts.flatMap(p=>p.pins).length,118);
  assert.equal(b.layout.holes.length,6);assert.equal(b.layout.vias.length,19);
  assert.deepEqual(b.parts.find(p=>p.ref==="J3").pins.map(p=>p.net),["PWR_1","GND","CAN_L","CAN_H"]);
  assert.deepEqual(b.layout.outline,[0,0,120,82]);
  assert.equal(b.layout.tracks.length,325);
  assert.equal(R.delta(b,read(s)).changed.length,0);
});
