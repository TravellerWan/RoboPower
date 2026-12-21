"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("payload").textContent);
$("payload").remove();
for(const el of document.querySelectorAll("[data-icon]")) el.insertAdjacentHTML("afterbegin",icon(el.dataset.icon));
const state={view:null,board:null,ref:"",base:"",busy:false,page:"board",manual:[],smt:[],separate:false,
  edits:{"2":"000","4":"000"},history:[],focusSwap:false,filter:"all",wire:null,stale:false,
  follow:true,events:null,changeTimer:0,pending:false,findList:[],disposed:false,
  drafts:new Map(),remap:null};
const pcbType=typeof EDMT_EditorDocumentType!=="undefined"?EDMT_EditorDocumentType.PCB:3;
const number=id=>$(id).value===""?null:Number($(id).value);
const currentPart=()=>state.board?.byRef.get(state.ref);
const titleOf=p=>Assist.portTitle(p,state.base,data.titles);
const pattern=mode=>mode==="2"&&state.base&&!state.separate?state.base.slice(1):"000";
const baseline=()=>data.cases[$("mode").value+pattern($("mode").value)];
const compactLabel=selected=>selected?"XH 2.50":"端子 5.08";
const visible=(id,yes)=>{$(id).hidden=!yes;};
const pressed=(button,on)=>button.setAttribute("aria-pressed",String(on));
const label=(id,name,text)=>{$(id).innerHTML=icon(name)+clean(text);};
const amount=(mode="2")=>Array.from(pattern(mode)).filter((v,i)=>v!==state.edits[mode][i]).length;
const notice=(text,ok=false)=>{
  state.remap=null;visible("remap",false);
  $("info").innerHTML=text?icon(ok?"check":"warn")+`<span>${clean(text)}</span>`:"";
  $("info").classList.toggle("ok",ok);
  visible("info",text);
};
function markStale() {
  state.stale=true;
  $("boardName").className="needsRead";
  $("boardName").textContent="板图已变化，请重新读取";
  if(state.page==="wire") visible("issues",false);
  visible("remap",false);state.remap=null;
}
async function currentBoard() {
  try {
    if(state.stale) throw Error("当前板或引脚已变化，请先重新读取");
    return await RoboBoard.requireCurrent(eda,state.board,pcbType,Review);
  } catch(e) {markStale();throw e;}
}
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
  o.manual=state.manual.slice();
  return o;
}
function applyMode(mode) {
  $("mode").value=mode;
  for(const button of $("modes").querySelectorAll("button")) pressed(button,button.dataset.mode===mode);
  if(mode==="plan") return;
  data.roles.forEach((ref,i)=>$("port"+ref).value=state.edits[mode][i]);
}
function changeSockets(next) {
  const mode=$("mode").value;
  if(next===state.edits[mode]) return;
  state.history.push({mode,prior:state.edits[mode]});
  if(state.history.length>40) state.history.shift();
  state.edits[mode]=next;
  applyMode(mode);
  notice("");
  render();
}
function swapOne(ref,choice) {
  const idx=data.roles.indexOf(ref);
  if(idx<0) return;
  changeSockets(bits().split("").map((v,i)=>i===idx?choice:v).join(""));
}
function undo() {
  const mode=$("mode").value;
  const idx=state.history.map(h=>h.mode).lastIndexOf(mode);
  if(idx<0) return;
  state.edits[mode]=state.history.splice(idx,1)[0].prior;
  state.focusSwap=amount(mode)>0;
  applyMode(mode);
  notice("");render();
}
function meter(name,used,max,unit="A") {
  const over=used!=null&&used>max+.0000005;
  const desc=used==null?"未填":fmt(used);
  const pct=used==null||max<=0?0:Math.min(100,Math.max(0,100*used/max));
  return `<div class="meter ${over?"over":""}"><span>${name}</span><b>${desc} / ${fmt(max)} ${unit}</b>
    <div><i style="width:${pct}%"></i></div></div>`;
}
function design() {
  const o=options(),plan=o.mode==="plan";
  visible("fixed",!plan);visible("planning",plan);
  state.view=plan?null:data.cases[o.mode+bits()];
  let error=validate(o);
  let changes=[];
  if(!plan) {
    for(const id of ["vin","dc","aux"]) {
      const field=$(id),v=number(id);
      const bad=!field.validity.valid||(v!==null&&v<=0)||(id==="dc"&&v*Number(o.mode)>data.limits.motor_screen_a)||(id==="aux"&&v>.6);
      field.setAttribute("aria-invalid",String(bad));
      if(field.validity.badInput) error="请输入有效的数字";
    }
    const invalid=o.manual.filter(ref=>!state.view.rows.some(r=>r.ref===ref&&r.method!=="external_harness"));
    if(invalid.length) error="请核对手焊位号 "+invalid.join("、");
    Sockets.paint($("socketFields"));
    changes=Sockets.diff(baseline(),state.view,data.roles);
    visible("changes",changes.length);
    $("changes").innerHTML=Sockets.summary(changes);
    $("allXh").textContent=bits()==="111"?"全部换端子":"全部换 XH";
    $("meters").innerHTML=meter("电机合计",number("dc")==null?null:number("dc")*Number(o.mode),data.limits.motor_screen_a)+meter("5 V",number("aux"),.6);
    $("dc").placeholder="≤ "+fmt(data.limits.motor_screen_a/Number(o.mode));
    $("aux").placeholder="≤ 0.6";
    $("harnessSummary").textContent=(o.motor.startsWith("AMASS")?"XT30 (2+2)":"四位端子")+" · "+(o.can.startsWith("JST")?"XH":"三位端子");
    $("groupCount").innerHTML="<strong>装配</strong>"+["smt","hand","external"].map(k=>`<span>${k==="smt"?"SMT":methodLabels[k]} <b>${listRows(k).length}</b></span>`).join("")+icon("next");
  } else {
    $("planInfo").innerHTML=error?"":meter("合计 / 可用",requiredSum(o),o.supply_a-o.reserve_a)+
      `<p>每路可用 ${fmt((o.supply_a-o.reserve_a)/o.branches)} A · ${overLimit(o)?"超出":"余量"} ${fmt(Math.abs(o.supply_a-o.reserve_a-requiredSum(o)))} A</p>`;
  }
  const risk=!plan&&o.voltage<24;
  $("reviewNote").textContent=statusFor(o);
  $("reviewNote").classList.toggle("risk",risk||overLimit(o));
  $("generate").disabled=!!error||state.busy;
  return {o,error,changes};
}
function drawQuick() {
  const b=state.board;
  const keys=state.base?["J1","J2","J3","J4","J8"]:Assist.preferPorts(b.ports,state.ref);
  const nick={J1:"电池",J2:"CAN",J3:"电机 1",J4:"电机 2",J8:"5 V"};
  $("quick").innerHTML=keys.map(ref=>`<button data-jump="${clean(ref)}" aria-pressed="${ref===state.ref}" title="${clean(ref+" "+titleOf(b.byRef.get(ref)))}"><span>${clean(state.base?nick[ref]:ref)}</span></button>`).join("")+
    `<button data-find="true" aria-label="搜索全部接口" title="搜索全部接口（/）">${icon("search")}全部</button>`;
}
function showPart(ref) {
  state.ref=ref;
  const p=currentPart();
  if(!p) return;
  $("connector").innerHTML=`<b>${clean(p.ref)}</b><strong>${clean(titleOf(p)||"当前器件")}</strong><small>${p.pins.length} 针</small>${icon("down")}`;
  $("connector").setAttribute("aria-label",p.ref+" "+titleOf(p)+"，切换接口");
  drawQuick();
  $("functionLabel").textContent=state.base?"功能":"";
  $("padList").innerHTML=p.pins.map(pin=>{
    const [tone,name]=Assist.signal(pin.net,state.base);
    return `<div class="pad ${tone}"><b>${clean(pin.no)}</b><code>${clean(pin.net||"未接")}</code><span>${name}</span></div>`;
  }).join("");
  const refRow=data.cases[state.base]?.rows.find(r=>r.ref===p.ref);
  const fields=[p.mpn,p.code].filter(Boolean);
  let caption=fields.length?"板上 "+fields.join(" · "):"板上未读到型号或料号";
  if(!p.code&&p.mpn&&p.mpn===refRow?.manufacturer_part&&refRow.supplier_part) caption+="　模板候选 "+refRow.supplier_part;
  if(refRow&&((p.mpn&&p.mpn!==refRow.manufacturer_part)||(p.code&&p.code!==refRow.supplier_part))) caption+="　与模板候选不同，需查料";
  $("actual").textContent=caption;
  visible("actual",!!state.base||!p.mpn||!!p.code);
  $("cable").disabled=!!Assist.checkable(p);
  visible("motorDemo",!!state.base&&/^J[34]$/.test(ref));
}
function drawSwap(context) {
  const p=currentPart(),ready=state.base&&p&&data.roles.includes(p.ref)&&!state.separate;
  visible("swap",ready);
  visible("swapResult",false);
  if(!ready) return false;
  const choice=state.edits["2"][data.roles.indexOf(p.ref)];
  for(const button of $("quickSwap").querySelectorAll("button")) pressed(button,button.dataset.swap===choice);
  const active=state.focusSwap&&context.o.mode==="2"&&context.changes.length>0;
  $("swapLabel").textContent="试换 "+p.ref;
  const initial=data.cases[state.base].compact.includes(p.ref);
  const pending=Number(choice)!==Number(initial);
  $("swapHelp").textContent=`原板为 ${compactLabel(initial)} mm · ${pending?"新插座需核对插头方向与尺寸":"仅影响另存的双路模板"}`;
  if(active) {
    const {changes,error}=context;
    visible("swapResult",true);
    const line=changes.map(c=>`<div><b>${c.ref} · 脚序${c.pinState}</b> <span>${clean(c.sourcing)}</span></div>`).join("");
    $("swapResult").innerHTML=line+`<button class="link" id="seeBuild">${error?"调整参数":"查看全部改动"}${icon("next")}</button>`+
      (error?`<p class="error">${clean(error)}</p>`:"");
  }
  return active;
}
function render() {
  const page=state.page,board=page==="board",build=page==="builder",wire=page==="wire",parts=page==="assembly";
  const active=!!currentPart(),sub=wire||parts;
  visible("back",sub);
  document.querySelector("nav").hidden=sub;
  $("back").lastChild.nodeValue=wire?"返回当前 PCB":"返回模板设计";
  const context=design();
  visible("boardPage",board);visible("builder",build);visible("wirePage",wire);visible("assembly",parts);
  visible("live",active);visible("empty",!active);
  pressed($("boardTab"),board||wire);pressed($("buildTab"),build||parts);
  visible("statusLine",board||state.stale);
  visible("refresh",!sub||state.stale);
  pressed($("follow"),state.follow);
  const changed=amount()+amount("4");
  visible("count",changed>0);$("count").textContent=String(changed);
  const swapping=board&&active&&drawSwap(context);
  visible("follow",board&&active&&!state.stale&&!swapping);
  $("follow").title=state.events?.selected?"随 PCB 的选择更新":"选中单个器件后同步，暂停时保留当前接口";
  visible("reviewNote",build&&!context.error);
  const generating=build||swapping;
  visible("boardActions",board&&active&&!swapping);
  visible("wireActions",wire);visible("output",generating);visible("finish",parts);
  const {o,error,changes}=context;
  visible("undo",generating&&state.history.some(i=>i.mode===o.mode));
  let hint="";
  if(generating) {
    const plan=o.mode==="plan";
    const text=plan?"导出接线规划":o.mode==="4"?"另存四路原理图与清单":
      swapping?`另存 ${changes.length===1?changes[0].ref+" ":changes.length+" 处"}换座工程`:"另存双路工程与清单";
    label("generate","export",text);
    hint=error|| (plan?"仅生成接线表和参数，不生成电路":o.mode==="4"?"仅生成模板原理图和清单，不含 PCB":swapping?"从模板另存，原板不变 · 换座后需重铺铜和 DRC":"从模板新建，不复制原板的其他改动");
    $("generate").disabled=!!error||state.busy||(state.stale&&!!state.base&&o.mode==="2"&&!state.separate);
  } else if(board&&active) {
    hint=Assist.checkable(currentPart())||(state.base?"可直接拖入线束表，或点核对线束手动填写":"按板上原始网名核线 · 不推断供电参数");
  } else if(wire) {
    hint="核对仅比较信号定义，插头方向仍需断电确认";
    $("compare").disabled=state.stale||state.busy;
  } else if(parts) {
    label("finish","check","完成分组");
    hint="当前模板内生效，外接件单独列出";
  }
  $("delivery").textContent=hint;
  $("delivery").classList.toggle("error",generating&&!!error);
  visible("delivery",hint);
  document.querySelector("footer").hidden=board&&!active&&$("info").hidden;
  if(state.stale&&board) {
    $("locate").disabled=$("cable").disabled=$("exportWire").disabled=true;
  } else if(board&&active) {
    $("locate").disabled=$("exportWire").disabled=false;
    $("cable").disabled=!!Assist.checkable(currentPart());
  }
  for(const id of ["tryCan","loadCable","demoSwitch","sample"]) $(id).disabled=state.stale;
  for(const b of $("quickSwap").querySelectorAll("button")) b.disabled=state.stale;
  updateSelectionWatch();
  return context;
}
function go(page,clear=true) {
  const main=document.querySelector("main");
  if(clear) notice("");
  if(page!==state.page) main.scrollTop=0;
  if(state.page==="wire"&&page!=="wire") {
    state.wire=null;$("wireGrid").replaceChildren();$("issues").replaceChildren();$("wireHelp").textContent="";
  }
  if(page!=="board") state.focusSwap=false;
  state.page=page;
  render();
}
function choose(ref) {
  if(!state.board?.byRef.has(ref)) return;
  if($("finder").open) $("finder").close();
  state.focusSwap=false;
  showPart(ref);
  go("board");
  document.querySelector("main").scrollTop=0;
}
function displayBoard(board) {
  const id=RoboBoard.identify(board,data);
  $("boardName").className="connected";
  $("boardName").textContent=(id?"双路板":"当前板")+" · "+board.parts.length+" 个位号 · "+board.parts.reduce((n,p)=>n+p.pins.length,0)+" 脚";
  return id;
}
function noBoard(failed) {
  $("boardName").textContent=failed?"读取失败":"未连接 PCB";
  $("boardName").className="";
  $("emptyTitle").textContent=failed?"暂时读不到 PCB":"当前不是 PCB 页面";
  $("emptyHelp").textContent=failed?"请确认当前标签是 PCB，并检查扩展的工程读取权限。":"打开 PCB 后，选中要查看的接口，再点重新读取。";
}
function clearDraft() {
  state.drafts.clear();
  state.history=[];
  state.edits={"2":pattern("2"),"4":"000"};
  state.manual=[];state.smt=[];
  $("profile").value=data.base.profile;$("motor").value=data.base.motor;$("canEnd").value=data.base.can;
  $("vin").value=data.base.voltage;$("aux").value=$("dc").value="";
  for(const id of ["voltage","supply_a","reserve_a","branches","branch_dc_a"]) $(id).value=data.plan[id];
  applyMode("2");
}
async function refreshBoard(source="manual") {
  const previous=state.board,active=state.ref;
  let board;
  try {
    board=await RoboBoard.read(eda,pcbType,Review);
  } catch(e) {
    if(previous) markStale();
    else {noBoard(true);go("board");}
    throw e;
  }
  const same=RoboBoard.sameBoard(previous,board);
  if(source==="select"&&(!board?.selected||(same&&state.ref===board.selected))) {
    if(same) state.seenId=board.byRef.get(board.selected)?.id||"";
    return;
  }
  if(source==="tab"&&same&&(!board.selected||state.ref===board.selected)) return;
  if($("finder").open) $("finder").close();
  state.stale=false;
  state.board=board;state.ref="";state.focusSwap=false;
  state.seenId=board?.byRef.get(board.selected)?.id||"";
  if(!board) {
    state.base="";state.separate=true;
    noBoard(false);
    if(previous||source==="initial") clearDraft();
    go(source==="initial"||state.page==="builder"?"builder":"board");
    return;
  }
  state.base=displayBoard(board);
  state.separate=!state.base;
  if(!same) clearDraft();
  if(board.ports.length) {
    const first=board.selected||(RoboBoard.sameDoc(previous?.doc,board.doc)&&active)||(state.base?"J8":Assist.preferPorts(board.ports)[0]);
    showPart(board.ports.some(p=>p.ref===first)?first:board.ports[0].ref);
  } else {
    $("emptyTitle").textContent="还没找到接口";
    $("emptyHelp").textContent="在 PCB 上选中任意带编号焊盘的器件，再点重新读取。";
  }
  go("board");
  if(previous&&!same) notice("板图已变化，已按新板重读并重置模板设置");
}
function drawResults() {
  const ports=[...state.board.ports].sort((a,b)=>Number(a.ref.startsWith("F"))-Number(b.ref.startsWith("F")));
  const list=Assist.find(ports,$("search").value,p=>titleOf(p)+" "+
    p.pins.map(pin=>Assist.signal(pin.net,state.base)[1]).join(" ")+" "+(data.cases[state.base]?.rows.find(r=>r.ref===p.ref)?.supplier_part||""));
  state.findList=list;
  $("results").innerHTML=list.slice(0,120).map((p,i)=>`<button data-index="${i}" aria-pressed="${p.ref===state.ref}">
    <b>${clean(p.ref)}</b><span>${clean(titleOf(p)||p.ref)}<small>${clean(p.pins.slice(0,6).map(pin=>pin.net||"—").join("  ·  "))}</small></span><i>${p.pins.length} 针</i></button>`).join("")+
    (list.length>120?"<p>只显示前 120 项，请继续输入。</p>":list.length?"":"<p>没找到。试试位号、网络或在 PCB 上选中器件。</p>");
}
function openFinder() {
  if(!state.board||state.busy||$("finder").open) return;
  $("search").value="";
  drawResults();
  $("finder").showModal();$("search").focus();
  updateSelectionWatch();
}
function drawAssembly() {
  const q=$("partSearch").value.trim().toUpperCase();
  const candidates=listRows("all").filter(row=>[row.ref,row.item,row.supplier_part,row.manufacturer_part,row.package].some(s=>s?.toUpperCase().includes(q)));
  const current=candidates.filter(r=>state.filter==="all"||method(r)===state.filter);
  if(q) current.sort((a,b)=>Number(b.ref===q)-Number(a.ref===q));
  $("filters").innerHTML=["all","smt","hand","external"].map(k=>`<button data-kind="${k}" aria-pressed="${k===state.filter}">${({all:"全部",smt:"SMT",hand:"手焊",external:"外接"})[k]} ${k==="all"?candidates.length:candidates.filter(r=>method(r)===k).length}</button>`).join("");
  $("partList").innerHTML=current.map(row=>{
    const fixed=data.tht.includes(row.ref)||row.method==="external_harness"||!row.method.startsWith("jlc_smt");
    const kind=method(row),title=kind==="smt"?"SMT":methodLabels[kind];
    const other=kind==="smt"?"手焊":"SMT";
    return `<div class="component"><b>${clean(row.ref)}</b><span>${clean(labelFor(row.ref))}<small>${clean(row.supplier_part||"料号待核")} · ${clean(row.package)}</small></span>
      <button data-part="${clean(row.ref)}" class="${kind}" ${fixed?"disabled":""} title="${fixed?"固定分组":"改为"+other}" aria-label="${clean(row.ref)} ${title}${fixed?"固定分组":"，改为"+other}">${title}${fixed?"":icon("swap")}</button></div>`;
  }).join("")||"<p>没有匹配项，请调整分组或搜索词。</p>";
}
function changeMethod(ref) {
  const row=state.view.rows.find(r=>r.ref===ref);
  if(!row||data.tht.includes(ref)||!row.method.startsWith("jlc_smt")) return;
  const newMethod=method(row)==="smt"?"hand":"smt";
  state.manual=state.manual.filter(r=>r!==ref);
  state.smt=state.smt.filter(r=>r!==ref);
  if(newMethod!==method(row)) (newMethod==="hand"?state.manual:state.smt).push(ref);
  render();drawAssembly();
  const after=$("partList").querySelector('[data-part="'+ref+'"]');
  after?.focus({preventScroll:true});
  notice(ref+" 已改为"+methodLabels[newMethod]+" · SMT "+listRows("smt").length+" / 手焊 "+listRows("hand").length,true);
}
async function task(run,quiet=false) {
  if(state.busy||state.disposed) return;
  state.busy=true;
  updateSelectionWatch();
  for(const el of document.querySelectorAll("main,header,footer,#statusLine")) el.inert=true;
  document.body.setAttribute("aria-busy","true");
  if(!quiet) notice("");
  try {await run();}
  catch(e) {notice(e?.message||"请检查扩展权限和当前文档");}
  finally {
    state.busy=false;
    for(const el of document.querySelectorAll("main,header,footer,#statusLine")) el.inert=false;
    document.body.removeAttribute("aria-busy");
    render();
    if(state.pending) {
      const queued=state.pending;
      state.pending=false;
      scheduleRead(queued);
    }
  }
}
async function exportWiring() {
  await currentBoard();
  const body=csvText(RoboBoard.wiring(state.board));
  await eda.sys_FileSystem.saveFile(new Blob([body],{type:"text/csv;charset=utf-8"}),"RoboPower_current.csv");
}
async function saveProject() {
  const {o,error,changes}=design();
  if(error) throw Error(error);
  const tied=state.base&&!state.separate&&o.mode==="2";
  if(tied) await currentBoard();
  const key=o.mode==="plan"?"plan":o.mode+bits();
  let files;
  if(key==="plan") {
    files={"design_spec.json":JSON.stringify(o,null,2),"wiring_plan.csv":csvText(planRows(o))};
  } else {
    const project=await eda.sys_FileSystem.getExtensionFile("templates/"+key+".gz");
    if(!project) throw Error("未读到扩展模板，请重新导入 RoboPower 扩展");
    files=await packageFiles(o,project);
    if(changes.length) {
      files["socket_changes.csv"]=csvText([["位号","原间距 mm","新间距 mm","脚序变化","板端网络","候选物料","待查"],
        ...changes.map(c=>[c.ref,c.from?"2.50":"5.08",c.to?"2.50":"5.08",c.pinState,c.pins.join(" / "),c.sourcing,"配对插头、方向和尺寸"])]);
    }
  }
  const output=storedZip(files);
  if(tied&&!RoboBoard.sameDoc(state.board.doc,await eda.dmt_SelectControl.getCurrentDocumentInfo())) {
    markStale();throw Error("文档已变化，未导出。请重读当前板");
  }
  await eda.sys_FileSystem.saveFile(output,"RoboPower_"+key+".zip");
  notice(key==="plan"?"保存后解压查看接线规划":"保存后解压，打开 project 下的 .eprj3。改板须复查铺铜与 DRC。",true);
}
