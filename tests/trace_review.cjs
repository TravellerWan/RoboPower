const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs");
const R=require("../studio/trace_review.js"),read=require("../studio/board_reader.js");
const pad=(no,net,x,y)=>({no,net,x,y,layer:1,w:1,h:1,shape:"RECT"});
const shunt={ref:"RS4",pins:[pad("1","IN",0,5),pad("2","OUT",2,5)]};
const ic={ref:"IC9",pins:[pad("A","IN",0,1),pad("B","OUT",2,1),pad("C","RT",1,0)]};
const demo=()=>({parts:[shunt,ic],layout:{vias:[],tracks:[[1,"IN",0,5,-3,5,.6],[1,"OUT",2,5,5,5,.6],
 [1,"IN",0,5,0,1,.23],[1,"OUT",2,5,2,1,.23]]}});
test("非模板板按自定义位号和网名追踪",()=>{
 const r=R.pair(demo(),shunt,ic);assert.equal(r.area,8);assert.deepEqual(r.paths.map(p=>p.length),[4,4]);
});
test("外部板能找到入盘过宽与焊盘过孔",()=>{
 const b=demo();b.layout.tracks[0][6]=1.4;b.layout.vias.push([0,5,.3,.6,"IN"]);
 const x=R.overview(b);assert.equal(x.holes.length,1);assert.equal(x.axes[0].ref,"RS4");
 assert.match(R.pair(b,shunt,ic).reason,/过孔/);
});
test("取样端与过宽的主干接触时保留提醒",()=>{
 const b=demo();b.layout.tracks[0][6]=1.2;
 assert.match(R.pair(b,shunt,ic).reason,/取样线/);
});
test("阻止中途分叉、同网交叉和换层",()=>{
 for(const seg of [[1,"IN",0,3,-3,3,.2],[1,"IN",-1,3,1,3,.4]]) {
   const b=demo();b.layout.tracks.push(seg);assert.ok(R.pair(b,shunt,ic).reason);
 }
 const b=demo();b.layout.tracks[2][0]=2;
 assert.equal(R.pair(b,shunt,ic).paths.length,0);
});
if(process.env.ROBO_TEST_PCB) test("D3K2 浏览器算法与离线几何报告交叉核实",()=>{
 const b=read(fs.readFileSync(process.env.ROBO_TEST_PCB,"utf8"));
 const x=R.pair(b,b.parts.find(p=>p.ref==="R8"),b.parts.find(p=>p.ref==="U2"));
 assert.equal(x.area,16.69375,x.reason);
 assert.deepEqual(R.overview(b),{axes:[],holes:[]});
});
