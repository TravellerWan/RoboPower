"use strict";
const test=require("node:test"), assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const R=require("../studio/review_core.js");
const sample=n=>fs.readFileSync(path.resolve(__dirname,"../examples",n),"utf8");
const part={ref:"J3",motor:true,pins:["PWR_1","GND","CAN_L","CAN_H"].map((net,i)=>({no:String(i+1),net,role:i?net:"VCC"}))};
const good=()=>R.readHarness(sample("harness.json"),part);
test("软件基线一致仍未实测",()=>{
  const x=R.inspect(part,good());
  assert.equal(x.conflicts,0);assert.equal(x.hardware_verified,false);
});
test("确切定位错针并恢复",()=>{
  const rows=R.readHarness("\uFEFF"+sample("can_flipped.csv"),part);
  const x=R.inspect(part,rows);
  assert.deepEqual(x.rows.filter(r=>r.issue).map(r=>[r.board_pin,r.issue]),[["4","CAN H/L 反接"],["3","CAN H/L 反接"]]);
  [rows[2].board_pin,rows[3].board_pin]=["3","4"];
  assert.equal(R.inspect(part,rows).conflicts,0);
});
test("电源反接、重复脚、悬空、未知网络",()=>{
  const rows=good();
  [rows[0].board_pin,rows[1].board_pin]=["2","1"];
  assert.equal(R.inspect(part,rows).rows[0].issue,"电源极性冲突");
  rows[1].board_pin="2";rows[3].board_pin="";
  const x=R.inspect(part,rows);
  assert.equal(x.conflicts,3);assert.deepEqual(x.missing,["1","4"]);
  rows[2].device_signal="?";
  assert.equal(R.inspect(part,rows).conflicts,4);
});
test("拒绝错接口、重复设备脚、字段不完整和异常 CSV",()=>{
  const raw=sample("can_flipped.csv");
  for(const s of [raw.replace("J3","J4"),raw.replace("J3,2","J3,1"),raw.trim().slice(0,-3),raw.replace("VCC",'"VCC'),"{}",raw.replace("board_pin","ref")])
    assert.throws(()=>R.readHarness(s,part));
  assert.throws(()=>R.readHarness(sample("harness.json"),{...part,motor:false}));
});
test("陌生板逐字比较，不猜电压或把所有电源视为相同",()=>{
  const p={ref:"P4",pins:[{no:"B",net:"3.3V"},{no:"A",net:"CANH"}]};
  const rows=R.template(p,["5V","CAN_H"]);
  const check=R.inspect(p,R.readHarness(JSON.stringify(rows),p));
  assert.equal(check.conflicts,1);assert.equal(check.rows[0].issue,"供电定义冲突");
});
test("差异按实际脚号和几何比较，四路原理图不推断孔位",()=>{
  const a={parts:[part],layout:{tracks:[[1],[1]]}}, b=JSON.parse(JSON.stringify(a));
  b.parts[0].pins.reverse();b.parts[0].pins[0].net="GND";b.parts[0].pins[1].drill=1.2;
  b.parts[0].method="手焊";b.layout.tracks=[[1],[2]];
  const x=R.delta(a,b);
  assert.equal(x.commonPins,3);assert.equal(x.rewired,1);
  assert.deepEqual(x.changed[0].details.map(d=>d.name),["工艺","J3.3 孔径","J3.4 网络"]);
  assert.deepEqual(x.geometry.tracks,{plus:1,minus:1});
  delete b.layout;b.parts.push({...part,ref:"J5"});
  const y=R.delta(a,b);
  assert.equal(y.geometry,null);assert.equal(y.addedPins,4);assert.equal(y.changed[0].details.length,2);
});
test("混装候选料有冲突就列明，无证据仍待核",()=>{
  const catalog=[{code:"C28233",mpn:"CL21B104KCFNNNE",fields:{"容值":"100nF","额定电压":"100V","封装":"C0805"}},
    {code:"C77093",mpn:"GRM31CR71E106KA12L",fields:{"容值":"10uF","额定电压":"25V","封装":"C1206"}}];
  const p={ref:"C1",...catalog[0],spec:catalog[0].fields};
  const board={parts:["C1","C8","C9"].map(ref=>({...p,ref}))};
  const proposals=R.readBOM(sample("bom_conflict.csv"),board);
  assert.equal(R.material(p,proposals.get("C1"),catalog).conflicts.length,3);
  assert.equal(R.material(p,proposals.get("C8"),catalog).conflicts.length,0);
  assert.ok(R.material(p,proposals.get("C9"),catalog).pending.length);
  assert.ok(R.material({...p,spec:undefined},null,catalog).pending.length);
  assert.throws(()=>R.readBOM("ref,code\nC1,C1\nC1,C2",board));
  assert.throws(()=>R.readBOM("ref,code\nR1,C1",board));
  assert.equal(R.readBOM('Designator,Supplier Part\n"C8, C9",C28233',board).size,2);
});
