/* 板图使用原生坐标。缩放、定位和高亮只影响浏览器视图。 */
const groups={power:["RAW","FUSED","VBUS","SENSE_P","COMMON_S","PWR_1","PWR_2","PWR_3","PWR_4"],
  aux:["BUCK5","CTRL5","AUX_IN","AUX_F","ILIM","AUX_FLT"],ground:["GND"],can:["CAN_H","CAN_L","TERM"]};
const descriptions={RAW:"电池正极",GND:"公共地",CAN_H:"CAN 高",CAN_L:"CAN 低",PWR_1:"电机 1 正极",
  PWR_2:"电机 2 正极",PWR_3:"电机 3 正极",PWR_4:"电机 4 正极",VBUS:"受控母线",CTRL5:"控制板 5 V",
  EN_IN:"高电平使能",FAULT_N:"低有效故障",ADC_OUT:"电压采样",BUCK5:"降压输出",FUSED:"主保险后",
  TERM:"终端电阻",SENSE_P:"电流检测",AUX_IN:"辅助电源输入",AUX_F:"辅助保险后",ILIM:"限流设定",
  GATE:"栅极驱动",ENABLE:"开关使能",UV:"欠压检测",OV:"过压检测",COMMON_S:"公共源极"};
const groupOf=net=>Object.keys(groups).find(key=>groups[key].includes(net))||"signal";
let dragging=null, moved=false, camera=null;
function moveCamera() {
  const svg=$("diagram").querySelector(".pcb");
  if(!svg||!$("diagram").clientWidth) return;
  const cw=$("diagram").clientWidth, ch=$("diagram").clientHeight;
  const map=state.layer==="ports";
  const hint=cw>590?31:21;
  const base=map?Math.min((cw-(cw>665?151:23))/120,(ch-(ch>350?96:58))/82):Math.min((cw-26)/120,(ch-hint-23)/82);
  if(base<=0) return;
  const scale=base*state.zoom;
  const w=cw/scale, h=ch/scale;
  const x=(state.x||60)-w/2, y=(state.y||41)-h/2+(!map&&state.zoom===1?hint*.34/scale:0);
  camera={x,y,w,h,scale,base};
  svg.setAttribute("viewBox",[x,y,w,h].join(" "));
  $("fit").textContent=Math.round(state.zoom*100)+"%";
  $("viewHint").classList.toggle("overlay",state.zoom>1);
  hide("viewHint",map||state.index!==-1||state.zoom>1||state.mode!=="2");
  paintGuide();
}
function drawView() {
  const svg=$("diagram").querySelector(".pcb");
  if(!svg) return;
  svg.setAttribute("class","pcb "+state.layer);
  svg.classList.toggle("no-plane",!$("planes").checked);
  svg.classList.toggle("no-tears",!$("tears").checked);
  svg.classList.toggle("muted",state.net!=="all");
  active("#nets button","net",state.net);
  active("#layers button","layer",state.layer);
  all(".route,.drop",svg).forEach(g=>{
    const hot=state.net!=="all"&&g.classList.contains(state.net);
    g.classList.toggle("hot",hot);
    g.classList.toggle("faint",state.net!=="all"&&!hot);
  });
  all(".part",svg).forEach(el=>{
    el.classList.toggle("selected",state.selected===el.dataset.ref);
    all(".pin",el).forEach(p=>p.classList.toggle("hot",groupOf(p.dataset.net)===state.net));
  });
  moveCamera();
}
function closePart() {
  document.querySelectorAll(".selectionBox").forEach(el=>el.remove());
  state.selected=null; hide("partBox",true);
  all("#diagram .selected").forEach(p=>p.classList.remove("selected"));
}
function closeLens() {
  state.index=-1; hide("lens",true);
  all("#diagram .chosen").forEach(p=>p.classList.remove("chosen"));
}
function home() {
  state.x=0; state.y=0; state.zoom=1;
  closeLens(); moveCamera();
}
function resetView() {
  state.layer="assembly"; state.net="all";
  $("tears").checked=true; $("planes").checked=true;
  closePart(); home();
}
function setLayer(layer) {
  if (state.index>=0) home();
  closePart();
  if(layer==="ports") {home();state.net="all";}
  state.layer=layer;
  if((layer==="bottom"&&state.net!=="ground")||(layer==="top"&&state.net==="ground")) state.net="all";
  drawView();
}
function setNet(name) {
  if(state.index>=0) home();
  closePart();
  state.net=name;
  if(state.layer==="ports") state.layer="assembly";
  if(name==="ground") state.layer="bottom";
  else if(name!=="all"&&state.layer==="bottom") state.layer="top";
  drawView();
}
function zoomTo(factor,x,y) {
  if(!camera) return;
  if(state.layer==="ports") setLayer("assembly");
  closeLens();
  const old=state.zoom, level=Math.min(16,Math.max(1,old*factor));
  if(level<=1.001) return home();
  const rect=$("diagram").getBoundingClientRect();
  const a=x===undefined?rect.width/2:x-rect.left, b=y===undefined?rect.height/2:y-rect.top;
  state.x=camera.x+a/camera.scale+(rect.width/2-a)/(camera.base*level);
  state.y=camera.y+b/camera.scale+(rect.height/2-b)/(camera.base*level);
  state.zoom=level;
  moveCamera();
}
function inspectDrop(step=0) {
  const nodes=all("#diagram .drop");
  if(!nodes.length) return;
  closePart();
  const ix=state.index<0?Math.max(0,nodes.findIndex(n=>n.dataset.pad==="J2-1")):(state.index+step+nodes.length)%nodes.length;
  closeLens(); state.index=ix;
  const node=nodes[ix];
  const layer=node.classList.contains("l1")?"top":"bottom";
  $("tears").checked=true;
  state.layer=layer; state.net="all"; drawView();
  node.classList.add("chosen");
  const box=node.getBBox();
  state.zoom=10.5; state.x=box.x+box.width/2; state.y=box.y+box.height/2;
  $("dropName").textContent=`${ix+1} / ${nodes.length} · ${node.dataset.pad} · ${node.dataset.net}`;
  hide("lens",false); moveCamera();
}
function bindView() {
  all("#layers button").forEach(b=>b.onclick=()=>setLayer(b.dataset.layer));
  all("#nets button").forEach(b=>b.onclick=()=>setNet(b.dataset.net));
  $("planes").onchange=drawView;
  $("tears").onchange=()=>{closeLens(); drawView();};
  $("fit").onclick=home;
  $("less").onclick=()=>zoomTo(1/1.38);
  $("more").onclick=()=>zoomTo(1.38);
  $("full").onclick=()=>{document.body.classList.toggle("big");moveCamera();};
  $("inspect").onclick=()=>inspectDrop();
  $("prev").onclick=()=>inspectDrop(-1);$("next").onclick=()=>inspectDrop(1);
  $("closeLens").onclick=home;
  const el=$("diagram");
  new ResizeObserver(moveCamera).observe(el);
  el.addEventListener("wheel",e=>{
    if(state.mode!=="2"||e.ctrlKey||!camera||e.deltaY>0&&state.zoom===1) return;
    e.preventDefault();
    if(state.layer==="ports") setLayer("assembly");
    zoomTo(e.deltaY<0?1.21:1/1.21,e.clientX,e.clientY);
  },{passive:false});
  el.addEventListener("pointerdown",e=>{
    moved=false;
    if(!camera||state.mode!=="2"||e.button!==0||state.layer==="ports") return;
    dragging={clientX:e.clientX,clientY:e.clientY,x:state.x||60,y:state.y||41,id:e.pointerId};
  });
  el.addEventListener("pointermove",e=>{
    if(!dragging||dragging.id!==e.pointerId) return;
    const dx=e.clientX-dragging.clientX,dy=e.clientY-dragging.clientY;
    if(Math.hypot(dx,dy)<5&&!moved) return;
    if(!moved) { el.setPointerCapture(e.pointerId); closeLens(); }
    moved=true;
    state.x=Math.max(.1,Math.min(120,dragging.x-dx/camera.scale));
    state.y=Math.max(.1,Math.min(82,dragging.y-dy/camera.scale));
    moveCamera();
  });
  for(const event of ["pointerup","pointercancel","lostpointercapture"]) el.addEventListener(event,()=>dragging=null);
  el.addEventListener("click",e=>{
    if(moved) { moved=false;return; }
    const part=e.target.closest("[data-ref]");
    if(part) { partDetails(part.dataset.ref); return; }
    closePart();
  });
  el.addEventListener("dblclick",e=>{if(state.mode==="2"&&!e.target.closest("[data-ref]")) home();});
  el.addEventListener("keydown",e=>{
    const part=e.target.closest(".part");
    if(part&&["Enter"," "].includes(e.key)) {e.preventDefault();partDetails(part.dataset.ref);}
  });
  window.addEventListener("keydown",e=>{
    if(e.key!=="Escape"||$("modal").open) return;
    if(! $("partBox").hidden) closePart();
    else if(state.index>=0||state.zoom>1) home();
    else if(document.body.classList.contains("big")) document.body.classList.remove("big");
    else if(state.mode==="2") setNet("all");
  });
}
function method(row) {
  if(row.method==="external_harness") return "external";
  if(state.manual.includes(row.ref)) return "hand";
  if(state.smt.includes(row.ref)) return "smt";
  if(data.tht.includes(row.ref)||$("profile").value==="hand_assembly") return "hand";
  return row.method.startsWith("jlc_smt")?"smt":"hand";
}
const methodLabels={external:"外接",smt:"嘉立创 SMT",hand:"手焊"};
function methodControl(r) {
  if (r.method==="external_harness"||data.tht.includes(r.ref)) return clean(methodLabels[method(r)]);
  return `<select data-assign="${r.ref}" aria-label="${r.ref} 的工艺"><option value="smt" ${method(r)==="smt"?"selected":""}>嘉立创 SMT</option><option value="hand" ${method(r)==="hand"?"selected":""}>手焊</option></select>`;
}
function applyMethod(e) {
  const ref=e.target.dataset.assign;
  if(!ref) return;
  const choice=e.target.value;
  state.manual=state.manual.filter(r=>r!==ref);
  state.smt=state.smt.filter(r=>r!==ref);
  const row=state.view.rows.find(r=>r.ref===ref);
  if(row&&method(row)!==choice) (choice==="smt"?state.smt:state.manual).push(ref);
  display(); message(ref+" 已分到"+methodLabels[choice]);
}
function portTarget(ref,o) {
  if(ref==="J1") return "板侧 XT60 公头引线 → 电池母头";
  if(ref==="J2") return "5.08 mm 端子 → "+data.can[o.can];
  if(/^J[3456]$/.test(ref)) return "5.08 mm 端子 → "+data.motors[o.motor];
  if(data.roles.includes(ref)) return (o.compact.includes(ref)?"XH 2.50 mm":"5.08 mm 端子")+" → 控制板 XH 线束";
  if(ref==="J9") return "接外部制动吸收器";
  if(ref==="JP1") return "端点才接入 120 Ω，默认断开";
  if(ref.startsWith("F")) return "外接直流保险，须验证分断能力";
  return "";
}
function partDetails(ref) {
  if(!state.view||!Object.hasOwn(state.view.pins,ref)) return;
  closePart(); closeLens(); state.selected=ref;
  const selected=$("diagram").querySelector('.part[data-ref="'+ref+'"]');
  const rightSide=selected&&selected.getBoundingClientRect().left>$("diagram").getBoundingClientRect().left+$("diagram").clientWidth*.58;
  $("partBox").classList.toggle("onLeft",!!rightSide);
  if (selected) {
    const b=selected.getBBox();
    const edge=document.createElementNS("http://www.w3.org/2000/svg","rect");
    const attrs={x:b.x-.65,y:b.y-.65,width:b.width+1.3,height:b.height+1.3,rx:.6,fill:"none",
      stroke:"#dfff73","stroke-width":.32,"pointer-events":"none","class":"selectionBox"};
    for(const [tag,value] of Object.entries(attrs)) edge.setAttribute(tag,value);
    selected.ownerSVGElement.appendChild(edge);
  }
  const r=state.view.rows.find(x=>x.ref===ref), pins=state.view.pins[ref];
  const connected=portTarget(ref,options());

  const rows=pins.map((net,i)=>`<button class="pinRow" data-focus="${clean(net)}"><b>${i+1}</b>${clean(net)}<small>${clean(descriptions[net]||"网络")}</small></button>`).join("");
  const info=[...(r.risks||[])];
  if(ref==="J2"||/^J[3456]$/.test(ref)) info.unshift("按板端脚序列出，线束须断电逐针核对。");
  if(ref==="U2"||ref==="J10") info.unshift("故障停机与防止自动重启需外部联锁。");
  if(ref==="J8") info.unshift("电机关闭时可能仍有 5 V，避免与 USB 反灌。");
  if(ref==="R8") info.unshift("独立取样，未在电压检测端扩铜。");
  const edge=data.roles.includes(ref)?`<button id="swapPart" class="outline">切换到 ${options().compact.includes(ref)?"5.08 mm 端子":"XH 2.50 mm"}</button>`:"";
  $("partBox").innerHTML=`<div class="between"><h3>${ref} · ${clean(labelFor(ref))}</h3><button class="square" aria-label="关闭详情" id="closePart">${icon("close")}</button></div>
    <p>${clean(r.item)}</p><small>${clean(connected||r.package||"封装待核实")}</small>${rows}
    <div class="between" style="margin-top:10px"><small>装配工艺</small>${methodControl(r)}</div>${edge}
    <small class="notes">${clean(info.map(t=>t.replace(/。$/,"")).join(" · "))}</small>`;
  $("partBox").insertAdjacentHTML("beforeend",`<button id="rvFromPart" class="link">${icon("route")}${ref.startsWith("J")?"逐针核对线束":"查同料与规格"}</button>`);
  $("rvFromPart").onclick=()=>openReview(ref.startsWith("J")?"cable":"parts",ref);
  if(["R8","U2"].includes(ref)&&state.mode==="2") {
    $("partBox").insertAdjacentHTML("beforeend",'<button id="partKelvin" class="outline">看开尔文取样铜形</button>');
    $("partKelvin").onclick=showKelvin;
  }
  hide("partBox",false);
  $("closePart").onclick=closePart;
  all("#partBox .pinRow").forEach(p=>p.onclick=()=>{
    const group=groupOf(p.dataset.focus);
    if(state.mode!=="2") {message("四路只显示端子脚序");return;}
    state.net=group; state.layer=group==="ground"?"bottom":"top"; drawView();
  });
  if($("swapPart")) $("swapPart").onclick=()=>{
    const sel=$("port"+ref);
    sel.value=sel.value==="1"?"0":"1"; refresh();
  };
  drawView();
}
function stats() {
  const o=options();
  let list;
  if(o.mode==="2") {
    const g=state.view.facts;
    list=[["chip",g.components,"个","板上位号","wiring"],["turns",g.corners.right_or_acute,"处","普通直角或锐角","checks"],
      ["drop",g.copper.teardrops,"处","焊盘与过孔泪滴","lens"],["mask",Object.keys(g.copper.layers).length,"层","GND 铺铜","bottom"]];
  } else if(o.mode==="4") {
    list=[["chip",state.view.rows.length,"个","原理图位号","wiring"],["ports",4,"路","电机接口","wiring"],
      ["cable",16,"针","电机脚序","wiring"],["battery","1.125","A","每路等分上限","checks"]];
  } else {
    const ok=!validate(o), a=o.supply_a-o.reserve_a;
    list=[["battery",ok?fmt(a):"—","A","可用电流","checks"],["ports",ok?o.branches:"—","路","计划支路","wiring"],
      ["cable",ok?fmt(a/o.branches):"—","A","每路等分","wiring"],["report",ok?fmt(requiredSum(o)):"—","A","需求合计","checks"]];
  }
  $("stats").innerHTML=list.map(([ic,n,u,title,task])=>`<button data-task="${task}" class="metric">${icon(ic)}<span><b>${n}<small>${u}</small></b><small>${title}</small></span></button>`).join("");
  all("#stats button").forEach(b=>b.onclick=()=>{
    if(b.dataset.task==="lens") inspectDrop();
    else if(b.dataset.task==="bottom") {home();$("planes").checked=true;setLayer("bottom");}
    else activatePage(b.dataset.task);
  });
}
function flow() {
  const o=options(),plan=o.mode==="plan", err=validate(o);
  if(plan&&err) { $("diagram").innerHTML=`<div class="flow"><p>${clean(err)}</p></div>`;return; }
  const a=o.supply_a-o.reserve_a,total=requiredSum(o);
  const title=plan?"电流分配与接线规划":"四路电机接口";
  const info=plan?"自定义电源 · 只输出接线规划和电流预算":"原理图的接线示意 · 点击接口可查看引脚定义";
  const cells=(plan?o.labels:["J3","J4","J5","J6"]).map((ref,i)=>plan?
    `<div class="flowCell"><small>支路 0${i+1}</small><b>${clean(ref)}</b><span>${channelsOf(o)[i].signal==="POWER"?"仅供电":channelsOf(o)[i].signal} · ${fmt(channelsOf(o)[i].current_a)} A</span><small>等分 ${fmt(a/o.branches)} A</small></div>`:
    `<button class="flowCell" data-ref="${ref}"><small>外接 F${i+1} → ${ref}</small><b>电机 ${i+1}</b><span>＋　−　L　H</span><small>${clean(data.motors[o.motor])}</small></button>`).join("");
  const summary=plan?`${fmt(o.voltage)} V · ${fmt(o.supply_a)} A　→　预留 ${fmt(o.reserve_a)} A　→　可用 ${fmt(a)} A`:
    "7S 供电　→　F0 保险　→　母线保护　→　各路保险";
  const end=plan?(overLimit(o)?"超出预算 "+fmt(total-a)+" A，请减小负载或重新分配。":"合计需求 "+fmt(total)+" A，剩余 "+fmt(a-total)+" A。"):"J2 接 CAN 收发器。J8 单独输出 5 V，J10 控制使能。当前模板没有四路 PCB。";
  $("diagram").innerHTML=`<section class="flow"><h1>${title}</h1><p>${info}</p><div class="flowInput">${summary}</div><div class="flowGrid">${cells}</div><p class="${plan&&overLimit(o)?"alert":""}">${end}</p></section>`;
}
function rowTable(headers,rows) {
  return `<table><thead><tr>${headers.map(t=>"<th>"+clean(t)+"</th>").join("")}</tr></thead><tbody>${rows.map(row=>"<tr>"+row.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")}</tbody></table>`;
}
function portRefs() {
  return Object.keys(state.view.pins).filter(ref=>ref.startsWith("J")||ref.startsWith("F")).sort((a,b)=>{
    const kind=k=>k.startsWith("J")?0:1;
    return kind(a)-kind(b)||a.localeCompare(b,"en",{numeric:true});
  });
}
function planRows(o) {
  const list=channelsOf(o);
  return [["支路","输入 V","每路需求 A","等分预算 A","信号","合计需求 A","可用 A","超额 A","待核实"],...o.labels.map((ref,i)=>
    [ref,o.voltage,list[i].current_a,fmt((o.supply_a-o.reserve_a)/o.branches,6),list[i].signal,fmt(requiredSum(o),6),
      fmt(o.supply_a-o.reserve_a,6),fmt(Math.max(0,requiredSum(o)-o.supply_a+o.reserve_a),6),data.signal_hints[list[i].signal]])];
}
function wireRows(o) {
  return [["板端","功能","脚号","网络","线束要求"],...portRefs().flatMap(ref=>
    state.view.pins[ref].map((net,i)=>[ref,labelFor(ref),i+1,net,portTarget(ref,o)]))];
}
function listRows(filter) {
  return state.view.rows.filter(r=>filter==="all"||method(r)===filter);
}
function bomRows(filter) {
  return [["位号","设计标值","封装","装配分组","候选编号","候选型号","复查事项"],...listRows(filter).map(r=>
    [r.ref,r.item,r.package,methodLabels[method(r)],r.supplier_part,r.manufacturer_part,r.risks.join("；")])];
}
function wiring() {
  const o=options(), filter=state.filter;
  active("[data-filter]","filter",filter);
  if(o.mode==="plan") {
    $("wireNote").textContent=statusFor(o);
    $("tables").innerHTML=validate(o)?"":rowTable(planRows(o)[0],planRows(o).slice(1).map(row=>row.map(clean)));
    return;
  }
  all("#wireTabs button").forEach(b=>{
    const k=b.dataset.filter;
    b.textContent=k==="wires"?"接口接线":(k==="all"?"全部物料":methodLabels[k])+" "+listRows(k).length;
  });
  const button=ref=>`<button class="link" data-jump="${ref}">${ref}</button>`;
  if(filter==="wires") {
    $("wireNote").innerHTML='<p>按板端 1 脚起列出。电机端的 2+2 插头须断电逐针核对，CAN 用双绞线。</p>';
    $("tables").innerHTML=rowTable(["位号","接口","板端脚序","连接方式"],portRefs().map(ref=>
      [button(ref),clean(labelFor(ref)),state.view.pins[ref].map((net,i)=>`<span class="linePin"><b>${i+1}</b>${net}</span>`).join(""),clean(portTarget(ref,o))]));
  } else {
    $("wireNote").innerHTML='<p>可调整单个贴片件的装配方式，生成时自动分单。直插件和外接件保留人工处理。</p>';
    const fields=listRows(filter);
    $("tables").innerHTML=fields.length?rowTable(["位号","规格与封装","候选料号","装配方式","复查事项"],fields.map(r=>
      [button(r.ref),clean(r.item)+"<small>"+clean(r.package||"待核实")+"</small>",clean(r.supplier_part||"—"),methodControl(r),clean(r.risks.join(" · ")||"核对规格")])):"<p>这组没有元件。可在全部物料中调整分组。</p>";
  }
  all("#tables [data-jump]").forEach(el=>el.onclick=()=>{
    activatePage("design");home();state.layer="assembly";state.net="all";partDetails(el.dataset.jump);
  });
}
function checks() {
  const o=options(),err=validate(o);
  const row=(title,desc,ok=true)=>`<div class="checkRow ${ok?"":"pending"}">${icon(ok?"check":"info")}<b>${clean(title)}</b><p>${clean(desc)}</p></div>`;
  let html=err?`<div class="alert">${clean(err)}</div>`:"";
  if(o.mode==="plan") {
    if(!err) {
      const a=o.supply_a-o.reserve_a,total=requiredSum(o);
      html+=row("电流预算",`可分配 ${fmt(a)} A，需求 ${fmt(total)} A。${overLimit(o)?"已超出预算，需重新配置。":"需求在预算内。"}`,!overLimit(o));
    }
    html+=row("适用范围","没有选择板卡、线材、保护或连接器。通用规划只估算电流并列出接线任务。",false);
    $("checkBody").innerHTML=html;return;
  }
  const l=data.limits, u=l.voltage_thresholds;
  html+='<h2>电源和保护</h2>';
  html+=row("电流筛查",`电池包预算 10 A。按当前保护设置，电机合计上限 4.5 A，${o.mode} 路等分每路 ${fmt(4.5/Number(o.mode))} A。控制板 5 V 按 0.60 A 筛查。${!o.loads.branch_dc_a||!o.loads.control_5v_a?"仍缺负载数据。":""}`,!!(o.loads.branch_dc_a&&o.loads.control_5v_a&&!err));
  html+=row("欠压恢复",`欠压关闭区间 ${fmt(u.uv_off_v.low,2)}–${fmt(u.uv_off_v.high,2)} V，恢复区间 ${fmt(u.uv_recover_v.low,2)}–${fmt(u.uv_recover_v.high,2)} V。输入满足条件也不能保证电机能启动。`,false);
  html+=row("5 V 控制支路","主保险后独立取电，经 F7、D6、U1 降压和 U3 限流到 J8。电机关闭时控制板仍可能带电，须防止与 USB 同时供电造成反灌。",false);
  html+=row("反接、浪涌与过流","主路由背靠背 MOS 和 LTC4368 保护，过流设定由 R8 决定。D1 和 D2 负责瞬态钳位。保险分断、负向瞬变、启动浪涌和热保护需实测。",false);
  html+=row("制动回馈",`J9 须接外部制动吸收器。按 29.4 V 升到 33 V 试算，板上标称电容只多储存约 ${fmt(l.regen.nominal_storage_j*1000,1)} mJ。${o.loads.regen_j!==undefined?"输入回馈 "+fmt(o.loads.regen_j*1000,1)+" mJ。":""}`,false);
  if(o.mode==="2") {
    const f=state.view.facts, c=f.copper, a=f.corners;
    const max=Math.max(...Object.values(f.can.delta_mm));
    html+='<h2>当前 PCB 几何回读</h2>';
    html+=row("网表与间距",`${f.connected_networks} 个网络 · ${f.pins} 个电气引脚 · ${f.tracks} 段走线。显式铜的最小异网间距 ${fmt(f.min_spacing_mm)} mm。`);
    html+=row("走线转角",`45° 转弯 ${a.bends_45} 处，普通直角或锐角 ${a.right_or_acute} 处。另有 ${a.junctions} 处分支和 ${a.pad_entries} 处焊盘或过孔垂直接入。`);
    html+=row("泪滴",`${c.by_target.pad} 个焊盘接入、${c.by_target.via} 个过孔接入。扩铜到异网最近 ${fmt(c.min_drop_gap_mm,4)} mm。R8 取样与窄间距芯片脚不扩铜。`);
    html+=row("双面地铜",`顶层约 ${c.layers.L1.percent}%，底层约 ${c.layers.L2.percent}%。悬浮铜岛 ${c.layers.L1.isolated+c.layers.L2.isolated} 个。地铜间隙按铺铜轮廓向外扩展 0.125 mm 后检查。`);
    html+=row("CAN H / L",`信号过孔 ${f.can.total_vias} 个，三组端子间最大长度差 ${fmt(max,4)} mm。底层地参考缺口面积 ${fmt(c.layers.L2.can_uncovered_mm2,4)} mm²，排除信号通孔焊盘外 0.6 mm 内区域。未做阻抗或波形验收。`);
    html+=row("设计依据",`按 LTC4368 手册缩短驱动与独立取样支路，R8 两路分别为 ${fmt(f.paths_mm["U2-9/R8-1"])} 和 ${fmt(f.paths_mm["U2-8/R8-2"])} mm。按 TPS2553 手册让 C9 靠近 U3，ILIM 至 R12 为 ${fmt(f.paths_mm["U3-5/R12-1"])} mm。`);
    const layout=state.view.layout_check,kv=layout.kelvin;
    html+=row("开尔文取样",`顶层直达两个焊盘。回路面积 ${fmt(kv.area_mm2,2)} mm²，靠近 U2 并行 ${fmt(kv.parallel_mm)} mm。R8 焊盘外取样线到同网主铜分别为 ${kv.paths.map(t=>fmt(t.outside_pad_gap_mm,2)).join(" 和 ")} mm。两端采样电阻，焊接误差待测。`,kv.independent);
    html+=row("布线细节",`轴向线宽超过焊盘 ${layout.wide_entries.length} 处，显式导线悬端 ${layout.open_ends.length} 处，穿越阻容焊盘间中心线 ${layout.passive_crossings.length} 处，过孔压焊盘 ${layout.via_in_pad.length} 处，最小丝印字高 ${layout.min_legend_mm} mm。`,layout.passed);
    html+='<button id="checkKelvin" class="outline">对照 D3 / D3K 取样铜形</button>';
    html+=comparisonTable();
    html+=row("原生复核",o.compact.length||!unchanged(o)?"当前参数仅做离线检查。生成后需在嘉立创重铺铜并复查 DRC。":"默认双路样例在嘉立创 4.1.128 首次打开和重铺后，均为 0 条违规、0 根飞线。此次显示的是离线模板，改版需复检。",!o.compact.length&&unchanged(o));
  } else {
    html+=row("四路方案","原理图和接线表含 4 个电机口和 16 个电机端子。布线、压降及电机分支保险待独立设计。",false);
  }
  html+='<div class="alert">当前仅供设计评审。尚未完成实板温升、故障切断、回馈、独立急停和防重启验证，禁止直接下单、接电池带载或装机。</div>';
  $("checkBody").innerHTML=html;
  if($("checkKelvin")) $("checkKelvin").onclick=showKelvin;
}
function activatePage(name,refreshNow=true) {
  state.page=name;
  active("[data-page]","page",name);
  $("checkLink").innerHTML=(name==="checks"?"返回设计":"查看检查项")+icon("chevron");
  document.body.classList.toggle("reviewMode",name==="review");
  for (const id of ["design","wiring","checks","review"]) hide(id,id!==name);
  if(name!=="design") {document.body.classList.remove("big");closePart();}
  if(refreshNow) display();
  moveCamera();
}
