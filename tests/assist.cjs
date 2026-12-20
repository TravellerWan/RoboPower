"use strict";
const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs");
const A=require("../extension/assist.js");
const R=require("../studio/review_core.js");
const B=require("../extension/board.js");
const parts=["F0","F1","J1","J2","J3","J4","J7","J8"].map(ref=>({
  ref,pins:[],mpn:"",code:""
}));
const motor=parts.find(p=>p.ref==="J3");
motor.mpn="XY128V-4P";
motor.pins=["PWR_1","GND","CAN_L","CAN_H"].map((net,i)=>({no:String(i+1),net}));
const aux=parts.find(p=>p.ref==="J8");
aux.pins=[{no:"1",net:"CTRL5"},{no:"2",net:"GND"}];
test("快速入口优先插座并保留当前位号",()=>{
  assert.deepEqual(A.preferPorts(parts,"J8"),["J1","J2","J3","J4","J8"]);
  assert.deepEqual(A.preferPorts(parts,"F0"),["J1","J2","J3","J4","F0"]);
});
test("搜索兼容全角、大小写、型号、网名和多个词",()=>{
  const match=q=>A.find(parts,q,p=>p.ref==="J8"?"5 V 供电":"").map(p=>p.ref);
  for(const q of ["ｊ３","J3 CAN-L","pwr_1","xy128v","CAN-H"]) assert.deepEqual(match(q),["J3"]);
  assert.deepEqual(match("5V"),["J8"]);
  assert.deepEqual(match("J8 CAN"),[]);
  assert.deepEqual(A.signal("CTRL5",false),["plain",""]);
});
test("粘贴保持中间空脚和原始信号名，不把两个信号拼成一个",()=>{
  assert.deepEqual(A.parseSignals("VCC, GND, CAN_H, CAN_L"),["VCC","GND","CAN_H","CAN_L"]);
  assert.deepEqual(A.parseSignals("VCC\r\n\r\nCAN_H\r\nCAN_L\r\n"),["VCC","","CAN_H","CAN_L"]);
  assert.deepEqual(A.parseSignals("5V，GND"),["5V","GND"]);
  assert.deepEqual(A.parseSignals("5V\tGND"),["5V","GND"]);
});
test("重复脚号和过长接口会说明原因",()=>{
  assert.equal(A.checkable(motor),"");
  assert.match(A.checkable({...motor,pins:[...motor.pins,motor.pins[1]]}),/多次/);
  assert.match(A.checkable({pins:Array(33).fill({no:"1"})}),/32/);
});
test("导入前识别单一位号，混合、缺列及 JSON 错误无通过结果",()=>{
  const csv=fs.readFileSync("examples/can_flipped.csv","utf8");
  assert.equal(A.fileRef(csv,R),"J3");
  assert.equal(A.fileRef(fs.readFileSync("examples/can_j3.json","utf8"),R),"J3");
  assert.throws(()=>A.fileRef(csv.replace("J3,3","J4,3"),R),/多个位号/);
  assert.throws(()=>A.fileRef("{",R),/JSON/);
  assert.throws(()=>R.readHarness("ref,board_pin\nJ3,1",motor));
});
test("旧版电机简写仅在双路模板识别后启用",()=>{
  const file=fs.readFileSync("examples/harness.json","utf8");
  const known=B.forCable(motor,true);
  assert.equal(R.inspect(known,R.readHarness(file,known)).conflicts,0);
  for(const part of [B.forCable(motor,false),B.forCable(aux,true)]) assert.throws(()=>R.readHarness(file,part));
});
test("选中与切板各用一个监听，销毁两次也不影响其他扩展",()=>{
  const listeners=new Map([["other",1]]);
  const attach=(id,type,fn)=>listeners.set(id,{type,fn});
  const emitter={addMouseEventListener:attach,addEditorTabEventListener:attach,
    removeEventListener:id=>listeners.delete(id),isEventListenerAlreadyExist:id=>listeners.has(id)};
  const listener=A.listen({pcb_Event:emitter,dmt_Event:emitter},()=>1,()=>2);
  assert(listener.selected&&listener.tabs);
  assert.deepEqual([...listeners.values()].slice(1).map(v=>[v.type,v.fn()]),[["selected",1],["toggle",2]]);
  listener.dispose();listener.dispose();
  assert.deepEqual([...listeners.keys()],["other"]);
});
test("事件缺失或被拒绝时不阻止手动重读",()=>{
  const listener=A.listen({pcb_Event:{addMouseEventListener(){throw Error("不可用");},removeEventListener(){}}},()=>1,()=>2);
  assert.equal(listener.selected,false);assert.equal(listener.tabs,false);listener.dispose();
});
