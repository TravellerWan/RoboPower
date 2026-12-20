"use strict";
// 手填时设备信号对应当前行的板端脚号，文件模式保留设备脚到板端脚的实际映射。
function wirePart() {
  const part=RoboBoard.forCable(currentPart(),!!state.base);
  const error=Assist.checkable(part);
  if(error) throw Error(error);
  return part;
}
function deviceSignal(pin) {
  return pin.role||pin.net||"";
}
function emptyWire(part) {
  return part.pins.map(pin=>({ref:part.ref,device_pin:pin.no,device_signal:"",board_pin:pin.no}));
}
function enterWire(part,rows=emptyWire(part),source="manual",fileName="") {
  state.wire={part,rows,source,fileName};
  const demo=source==="demo";
  go("wire");
  $("wireTitle").textContent=part.ref+" · 核对线束";
  label("clearWire","undo",source==="manual"?"清空":"手动填写");
  visible("demoBanner",demo);
  visible("issues",false);
  visible("demoSwitch",!!part.motor);
  $("demoSwitch").textContent=demo?"演示正确接法":"演示 CAN 错接";
  $("wireHelp").textContent=source==="file"?fileName+" · 左侧为板端，右侧为设备端":
    source==="demo"?"对照同一接口的设备信号和板端定义。":"按板端脚号填写设备信号。可直接粘贴一列，或拖入线束表。";
  drawWire();
}
function drawWire(result) {
  const {part,rows,source}=state.wire;
  const manual=source==="manual";
  const shown=rows.map((r,i)=>{
    const pin=part.pins.find(p=>p.no===r.board_pin),check=result?.rows[i];
    const expected=pin?deviceSignal(pin):"";
    const field=manual?`<input autocomplete="off" spellcheck="false" maxlength="64" aria-label="板端 ${clean(r.board_pin)} 脚对应的设备信号" data-signal="${i}" placeholder="填信号" value="${clean(r.device_signal)}">`:
      `<code>${clean(r.device_signal||"未填写")}</code>`;
    const hint=pin&&pin.net!==expected?`<small>${clean(pin.net)}</small>`:"";
    return `<div class="wireRow ${check?check.issue?"conflict":"match":""}">
      <div><b>${clean(r.board_pin||"—")}</b><span><code>${clean(expected||"未定义")}</code>${hint}</span></div>
      ${icon("arrow")}<div>${manual?"":"<b>"+clean(r.device_pin)+"</b>"}${field}</div>
      <span class="verdict">${check?icon(check.issue?"warn":"check"):""}</span>
      ${check?.issue?`<p>${clean(check.issue)}${expected?" · 板端需要 "+clean(expected):""}</p>`:""}
    </div>`;
  }).join("");
  $("wireGrid").innerHTML=`<div class="wireHead"><b>板端 · 期望信号</b><b>设备端 · ${manual?"实际信号":"脚号和信号"}</b></div>${shown}`;
  label("compare","check",result?"再次核对":"开始核对");
  if(!result) return;
  const issues=result.rows.filter(x=>x.issue);
  const details=result.missing.length?" · 漏接 "+result.missing.join("、")+" 脚":"";
  const good=!issues.length&&!result.missing.length;
  const text=good?part.pins.length+" 脚定义一致，实物方向仍需断电核对":
    issues.length+" 处冲突 · "+[...new Set(issues.map(r=>r.issue))].join("、")+details;
  $("issues").innerHTML=icon(good?"check":"warn")+`<span>${source==="demo"?"演示 · ":""}${clean(text)}</span>`;
  $("issues").className=good?"ok":"";
  visible("issues",true);
  if(source==="demo") $("demoSwitch").textContent=good?"演示 CAN 错接":"演示正确接法";
  const focus=$("wireGrid").querySelector(".conflict");
  (focus||$("issues")).scrollIntoView?.({block:"nearest"});
}
function manualWire(clear=false) {
  const part=wirePart();
  if(clear) state.drafts.delete(part.id);
  const rows=state.drafts.get(part.id)||emptyWire(part);
  state.drafts.set(part.id,rows);
  if(state.drafts.size>24) state.drafts.delete(state.drafts.keys().next().value);
  enterWire(part,rows);
  $("wireGrid").querySelector("input")?.focus({preventScroll:true});
}
function invalidateWire() {
  visible("issues",false);
  notice("");
  for(const el of $("wireGrid").querySelectorAll(".wireRow")) {
    el.classList.remove("conflict","match");
    el.querySelector(".verdict").replaceChildren();
    el.querySelector("p")?.remove();
  }
  label("compare","check","开始核对");
}
function signalInput(e) {
  if(e.target.dataset.signal===undefined) return;
  state.wire.rows[Number(e.target.dataset.signal)].device_signal=e.target.value.trim();
  invalidateWire();
}
function pasteSignals(e) {
  const start=e.target.dataset.signal;
  if(start===undefined||!e.clipboardData) return;
  const text=e.clipboardData.getData("text/plain");
  if(text.length>131072) {e.preventDefault();notice("请粘贴 128 KB 以内的信号列");return;}
  if(/^\s*(?:\{|\[|ref[,，])/i.test(text)) {
    e.preventDefault();
    task(()=>importText(text,"粘贴的线束表"));
    return;
  }
  const values=Assist.parseSignals(text);
  if(values.length<2) return;
  e.preventDefault();
  const first=Number(start);
  const {rows}=state.wire;
  if(values.length+first>rows.length||values.some(v=>v.length>64)) {
    notice("请从对应脚开始粘贴，每行一个信号，当前还可填 "+(rows.length-first)+" 行");return;
  }
  values.forEach((v,i)=>{rows[first+i].device_signal=v;});
  invalidateWire();drawWire();
  $("wireGrid").querySelectorAll("input")[Math.min(rows.length-1,first+values.length)]?.focus();
  if(rows.every(r=>r.device_signal)) task(checkWire);
}
async function checkWire() {
  const {rows,part,source}=state.wire;
  if(source==="manual"&&!rows.some(r=>r.device_signal)) {
    notice("请先填入设备信号，或选择下方的导入线束表");
    return;
  }
  await currentBoard();
  drawWire(Review.inspect(part,rows));
}
async function importText(text,name) {
  if(state.page==="wire") invalidateWire();
  const part=wirePart();
  const target=Assist.fileRef(text,Review);
  if(target&&target!==part.ref&&state.board.ports.some(p=>p.ref===target)) {
    await currentBoard();
    notice("文件写的是 "+target+"，当前选中 "+part.ref+"，尚未核对");
    state.remap={ref:target,text,name};
    label("acceptMap","swap","切到 "+target+" 并核对");
    visible("remap",true);
    return;
  }
  const rows=Review.readHarness(text,part);
  const result=Review.inspect(part,rows);
  await currentBoard();
  enterWire(part,rows,"file",name);
  drawWire(result);
}
async function importCable(file) {
  if(!file) return;
  if(state.page==="wire") invalidateWire();
  if(file.size>131072) throw Error("请选择 128 KB 以内的线束 CSV 或 JSON");
  let text;
  try {text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());}
  catch {throw Error("无法读取，请将线束表另存为 UTF-8 的 CSV 或 JSON");}
  await importText(text,file.name);
}
async function pickCable() {
  const selected=await eda.sys_FileSystem.openReadFileDialog([".csv",".json"],false);
  await importCable(Array.isArray(selected)?selected[0]:selected);
}
async function demoWire(correct=false) {
  const part=wirePart();
  if(!part.motor) return;
  await currentBoard();
  const rows=Review.template(part,["VCC","GND","CAN_L","CAN_H"]);
  if(!correct) [rows[2].board_pin,rows[3].board_pin]=["4","3"];
  enterWire(part,rows,"demo");drawWire(Review.inspect(part,rows));
}
async function blankTable() {
  const p=wirePart();
  await currentBoard();
  const safe=v=>/^[=+@\-＝＋＠－]/.test(String(v).trimStart())?"'"+v:v;
  const rows=[Review.columns,...p.pins.map(pin=>[safe(p.ref),"","",safe(pin.no)])];
  const ref=p.ref.replace(/[^0-9a-z_-]/gi,"_").slice(0,32);
  await eda.sys_FileSystem.saveFile(new Blob([csvText(rows)],{type:"text/csv;charset=utf-8"}),"RoboPower_"+ref+"_blank.csv");
  notice("请填写设备脚号 device_pin 和设备信号 device_signal 后再导入",true);
}
