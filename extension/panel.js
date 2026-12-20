"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("payload").textContent);
$("payload").remove();
const state={view:null,board:null,base:"",busy:false,manual:[],smt:[],separate:false};
const pcbType=typeof EDMT_EditorDocumentType!=="undefined"?EDMT_EditorDocumentType.PCB:3;
const number=id=>$(id).value===""?null:Number($(id).value);
const currentPart=()=>state.board?.byRef.get($("connector").value);
const baseline=()=>data.cases[state.base&&$("mode").value==="2"&&!state.separate?state.base:$("mode").value+"000"];
const currentBoard=()=>RoboBoard.requireCurrent(eda,state.board,pcbType,Review);
const notice=(text,ok=false)=>{
  $("info").textContent=text;
  $("info").classList.toggle("ok",ok);
  $("info").hidden=!text;
};
function options() {
  const mode=$("mode").value;
  if(mode==="plan") {
    const o={mode};
    for(const id of ["voltage","supply_a","reserve_a","branches","branch_dc_a"]) o[id]=number(id);
    o.labels=Number.isInteger(o.branches)&&validNumber(o.branches,1,8)?Array.from({length:o.branches},(_,i)=>"支路 "+(i+1)):[];
    return o;
  }
  const o={...clone(data.base),mode,voltage:number("vin"),motor:$("motor").value,can:$("canEnd").value,profile:$("profile").value};
  o.compact=data.roles.filter(ref=>$("port"+ref).value==="1");
  if(number("dc")!==null) o.loads.branch_dc_a=number("dc");
  if(number("aux")!==null) o.loads.control_5v_a=number("aux");
  o.manual=[...new Set($("hand").value.toUpperCase().split(/[,，、\s]+/).filter(Boolean))];
  return o;
}
function resetPorts() {
  if($("mode").value==="plan") return;
  for(const ref of data.roles) $("port"+ref).value=baseline().compact.includes(ref)?"1":"0";
}
function render() {
  const o=options(),plan=o.mode==="plan";
  $("fixed").hidden=plan;
  $("planning").hidden=!plan;
  state.view=plan?null:data.cases[o.mode+bits()];
  state.manual=o.manual||[];
  let error=validate(o);
  if(!plan) {
    const invalid=o.manual.filter(ref=>!state.view.rows.some(r=>r.ref===ref&&r.method!=="external_harness"));
    if(invalid.length) error="请核对手焊位号 "+invalid.join("、");
    if(["vin","dc","aux"].some(k=>$(k).validity.badInput)) error="请填写有效数字";
    Sockets.paint($("socketFields"));
    const changes=Sockets.diff(baseline(),state.view,data.roles);
    $("changes").hidden=changes.length===0;
    $("changes").innerHTML=Sockets.summary(changes);
    $("allXh").textContent=bits()==="111"?"全部换端子":"全部换 XH";
    $("settingsTitle").textContent="7S · "+fmt(o.voltage)+" V　电流、线束与装配";
    $("groupCount").textContent=["smt","hand","external"].map(k=>methodLabels[k]+" "+listRows(k).length).join("　/　");
    $("generate").textContent=o.mode==="2"?"另存双路工程与清单":"另存四路原理图与清单";
    $("delivery").textContent="使用内置模板，保留原板，不复制原板的其他改动";
  } else {
    $("planInfo").textContent=error?"":`可用 ${fmt(o.supply_a-o.reserve_a)} A，合计需求 ${fmt(requiredSum(o))} A`;
    $("generate").textContent="导出接线规划";
    $("delivery").textContent="仅生成接线表和参数，不生成电路";
  }
  $("groupCount").hidden=plan;
  $("reviewNote").textContent=error||statusFor(o);
  $("reviewNote").classList.toggle("error",!!error);
  $("generate").disabled=!!error||state.busy;
  return {o,error};
}
function showBuilder(show) {
  $("builder").hidden=$("output").hidden=!show;
  $("newDesign").hidden=show;
  if(show) render();
}
function showPart(conflicts=[]) {
  const p=currentPart();
  $("issues").hidden=true;
  if(!p) return;
  const bad=new Set(conflicts.map(r=>r.board_pin));
  $("padList").innerHTML=p.pins.map(pin=>`<span class="${bad.has(pin.no)?"conflict":""}"><b>${clean(pin.no)}</b> ${clean(pin.net||"未接")}</span>`).join("");
  const ref=data.cases[state.base]?.rows.find(r=>r.ref===p.ref);
  const fields=[p.mpn,p.code].filter(Boolean);
  let caption=fields.length?"板上 "+fields.join(" · "):"板上未读到型号或料号";
  if(!p.code&&p.mpn&&p.mpn===ref?.manufacturer_part&&ref.supplier_part) caption+="　模板候选 "+ref.supplier_part;
  if(ref&&((p.mpn&&p.mpn!==ref.manufacturer_part)||(p.code&&p.code!==ref.supplier_part))) caption+="　与模板候选不同，需查料";
  $("actual").textContent=caption;
  $("cable").disabled=p.pins.length>32;
}
async function refreshBoard() {
  const previous=state.board;
  const active=$("connector").value;
  state.board=null;state.base="";state.separate=false;
  $("live").hidden=$("liveNote").hidden=true;
  $("boardName").classList.remove("connected");
  $("boardName").textContent="正在读取当前 PCB…";
  showBuilder(false);
  $("newDesign").hidden=true;
  let board;
  try {
    board=await RoboBoard.read(eda,pcbType,Review);
  } catch(e) {
    $("boardName").textContent="未读取当前板";
    $("newDesign").hidden=false;
    throw e;
  }
  if(!board) {
    $("boardName").textContent="模板模式 · 打开 PCB 可核线";
    resetPorts();showBuilder(true);return;
  }
  state.board=board;
  state.base=RoboBoard.identify(board,data);
  $("boardName").textContent="当前 PCB · "+board.parts.length+" 个位号 · "+board.parts.reduce((n,p)=>n+p.pins.length,0)+" 脚";
  $("boardName").classList.add("connected");
  if(board.ports.length) {
    $("live").hidden=false;
    const initial=board.selected||(previous?.doc.tabId===board.doc.tabId&&active)||"J8";
    $("connector").replaceChildren(...board.ports.map(p=>new Option(p.ref+(state.base&&data.titles[p.ref]?"　"+data.titles[p.ref]:"")+" · "+p.pins.length+" 针",p.ref)));
    if(board.ports.some(p=>p.ref===initial)) $("connector").value=initial;
    showPart();
  }
  if(!state.base) {
    $("liveNote").hidden=false;
    $("liveNote").textContent=board.ports.length?"与双路模板不同，仅显示实读内容。可另选模板新建。":"未找到常用插座位号。选中器件后点“读取当前板”。";
  } else {
    $("mode").value="2";
    resetPorts();
  }
  showBuilder(!!state.base);
}
async function task(run) {
  if(state.busy) return;
  state.busy=true;
  document.querySelector("main").inert=true;
  $("generate").disabled=true;
  notice("");
  try {await run();}
  catch(e) {notice(e.message||"请检查扩展权限和当前文档");}
  finally {
    state.busy=false;
    document.querySelector("main").inert=false;
    if(!$("builder").hidden) render();
  }
}
async function checkCable() {
  const part=RoboBoard.forCable(currentPart(),!!state.base);
  const rawFile=await eda.sys_FileSystem.openReadFileDialog([".csv",".json"],false);
  const f=Array.isArray(rawFile)?rawFile[0]:rawFile;
  if(!f) return;
  if(f.size>131072) throw Error("请选择 128 KB 以内的线束 CSV 或 JSON");
  await currentBoard();
  const raw=new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer());
  const rows=Review.readHarness(raw,part);
  const result=Review.inspect(part,rows);
  const bad=result.rows.filter(x=>x.issue);
  showPart(bad);
  const issues=bad.map(r=>`${part.ref}.${r.board_pin||"?"} ${r.issue}`);
  if(result.missing.length) issues.push("漏接 "+result.missing.join("、"));
  $("issues").hidden=false;
  $("issues").classList.toggle("ok",!issues.length);
  $("issues").textContent=issues.length?issues.join(" · "):"逐针定义一致，实物方向仍需断电核对";
}
async function exportWiring() {
  await currentBoard();
  const body=csvText(RoboBoard.wiring(state.board));
  await eda.sys_FileSystem.saveFile(new Blob([body],{type:"text/csv;charset=utf-8"}),"RoboPower_current.csv");
}
async function saveProject() {
  const {o,error}=render();
  if(error) throw Error(error);
  if(state.base&&!state.separate&&o.mode==="2") await currentBoard();
  const key=o.mode==="plan"?"plan":o.mode+bits();
  let files;
  if(key==="plan") {
    files={"design_spec.json":JSON.stringify(o,null,2),"wiring_plan.csv":csvText(planRows(o))};
  } else {
    const project=await eda.sys_FileSystem.getExtensionFile("templates/"+key+".gz");
    if(!project) throw Error("未读到扩展模板，请重新导入 RoboPower 扩展");
    files=await packageFiles(o,project);
    const changes=Sockets.diff(baseline(),state.view,data.roles);
    if(changes.length) {
      files["socket_changes.csv"]=csvText([["位号","原间距 mm","新间距 mm","脚序变化","板端网络","候选物料","待查"],
        ...changes.map(c=>[c.ref,c.from?"2.50":"5.08",c.to?"2.50":"5.08",c.pinState,c.pins.join(" / "),c.sourcing,"配对插头、方向和尺寸"])]);
    }
  }
  const output=storedZip(files);
  await eda.sys_FileSystem.saveFile(output,"RoboPower_"+key+".zip");
  notice(key==="plan"?"请查看压缩包中的接线规划":"保存后解压，打开 project 下的 .eprj3。改板须复查铺铜与 DRC。",true);
}
$("socketFields").innerHTML=Sockets.fields(data.roles,signalNames);
for(const [id,entries] of [["motor",data.motors],["canEnd",data.can]]) {
  for(const [key,name] of Object.entries(entries)) $(id).add(new Option(name,key));
}
for(const id of ["voltage","supply_a","reserve_a","branches","branch_dc_a"]) $(id).value=data.plan[id];
$("builder").oninput=event=>{
  if(event.target.id==="mode") resetPorts();
  notice("");render();
};
$("socketFields").onclick=event=>{
  const b=event.target.closest("[data-ref-port]");
  if(!b) return;
  if(state.base&&$("mode").value==="2") {
    $("connector").value=b.dataset.refPort;
    showPart();
  }
  $("port"+b.dataset.refPort).value=b.dataset.choice;
  notice("");render();
  if(!$("changes").hidden) $("changes").scrollIntoView({block:"nearest"});
};
$("changes").onclick=e=>{if(e.target.id==="undoSockets") {resetPorts();notice("");render();}};
$("allXh").onclick=()=>{
  const value=bits()==="111"?"0":"1";
  for(const ref of data.roles) $("port"+ref).value=value;
  notice("");render();
};
$("connector").onchange=()=>{notice("");showPart();};
$("refresh").onclick=()=>task(refreshBoard);
$("locate").onclick=()=>task(async()=>{await currentBoard();await RoboBoard.locate(eda,state.board,currentPart());});
$("cable").onclick=()=>task(checkCable);
$("exportWire").onclick=()=>task(exportWiring);
$("generate").onclick=()=>task(saveProject);
$("newDesign").onclick=()=>{
  state.separate=true;
  resetPorts();notice("");showBuilder(true);
};
task(refreshBoard);
