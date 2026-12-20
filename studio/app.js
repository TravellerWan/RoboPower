"use strict";
const data = JSON.parse(document.querySelector("#payload").textContent);
document.querySelector("#payload").remove();
const $ = key => document.getElementById(key);
const all = (selector, scope = document) => [...scope.querySelectorAll(selector)];
const hide = (key, flag) => { $(key).hidden = !!flag; };
const glyphs = {
  board:"M4 4h16v16H4z M8 8h4v4H8z M16 8v7h-6v2 M4 12h3",
  cable:"M3 6h6v4H3z M15 14h6v4h-6z M9 8h5a3 3 0 0 1 0 6h-4a2 2 0 0 0 0 4h5 M3 8H1 M21 16h2",
  report:"M6 3h9l4 4v14H5V3z M14 3v6h5 M8 14l3 3 5-5",
  mask:"M3 8l9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5",
  help:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M9.4 9a2.7 2.7 0 1 1 4.1 2.4c-1.1.6-1.5 1.2-1.5 2.3 M12 17h.01",
  reset:"M3 12a9 9 0 1 1 2 5 M3 6v6h6",
  battery:"M3 6h16v12H3z M22 10v4 M7 10v4 M11 10v4 M15 10v4",
  chevron:"M9 5l7 7-7 7",left:"M15 5l-7 7 7 7",
  ports:"M2 6h20v12H2z M7 11v2 M12 11v2 M17 11v2",
  box:"M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7 5l9 5",
  arrow:"M3 12h17 M14 6l6 6-6 6",plus:"M12 5v14 M5 12h14",minus:"M5 12h14",
  pointer:"M5 3l14 9-7 1-3 7z M12 13l6 7",
  fit:"M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6",
  in:"M3 15v5h18v-5 M12 16V3 M7 8l5-5 5 5",out:"M3 15v5h18v-5 M12 3v12 M7 10l5 5 5-5",
  close:"M6 6l12 12 M6 18L18 6",
  check:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M8 12l3 3 6-6",
  info:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 11v5 M12 7h.01",
  lens:"M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15.5 15.5L21 21 M7 10h6 M10 7v6",
  turns:"M3 19h5l8-14h5 M3 14h3l8-12 M15 10l-5 10h10",
  drop:"M12 2s-7 9-7 13a7 7 0 0 0 14 0c0-4-7-13-7-13z M9 15c0 1.5 1.5 3 3 3",
  chip:"M6 6h12v12H6z M9 2v4 M15 2v4 M9 18v4 M15 18v4 M2 9h4 M2 15h4 M18 9h4 M18 15h4 M10 10h4v4h-4z",
  route:"M6 6h12l-8 12h8 M4 4h4v4H4z M16 16h4v4h-4z"
};
const icon = name => `<i aria-hidden="true"><svg viewBox="0 0 24 24"><path d="${glyphs[name]}"/></svg></i>`;
all("i[data-icon]").forEach(i => { i.outerHTML = icon(i.dataset.icon); });
const advanced = [
  ["branch_peak_a","每路峰值","A"],["peak_ms","峰值时间","ms"],["regen_j","回馈能量","J"],
  ["external_cap_uf","电机外接电容","µF"],["motor_path_drop_v","电机路径压降","V"],
  ["bus_off_ohm","断电测量 H / L","Ω"],["fuse_ambient_c","保险环境温度","°C"]
];
const plans = [["voltage","电源电压","V"],["supply_a","总电流","A"],["reserve_a","预留电流","A"],["branches","支路数","路"],["branch_dc_a","每路需求","A"]];
const unitFields = rows => rows.map(([key,label,unit]) =>
  `<div class="fieldrow"><label for="${key}">${label}</label><div class="number"><input id="${key}" type="number" step="${key==="branches"?1:"any"}" placeholder="未知"><span>${unit}</span></div></div>`).join("");
$("planInputs").innerHTML = unitFields(plans);
$("advancedInputs").innerHTML = unitFields(advanced);
$("socketFields").innerHTML=Sockets.fields(data.roles,signalNames);
for (const [key,values] of [["motor",data.motors],["canEnd",data.can]]) {
  for (const [name,title] of Object.entries(values)) $(key).add(new Option(title,name));
}
$("edition").textContent = data.offline ? "单文件版" : "本地工作台";
const state = { mode:"2", page:"design", view:null, key:"", filter:"wires", layer:"assembly", net:"all",
  selected:null, index:-1, zoom:1, x:0, y:0, manual:[], smt:[], generating:false, token:0, error:"",
  details:false,exportSpec:"",channels:[],planNames:[...data.plan.labels] };
const value = id => $(id).value === "" ? null : Number($(id).value);
const setValue = (id,val) => { $(id).value = val ?? ""; };
const active = (selector,key,match) => all(selector).forEach(b=>{
  const on=b.dataset[key]===match;
  b.classList.toggle("active",on);
  b.setAttribute("aria-pressed",on+"");
});
let notetimer;
function message(text) {
  clearTimeout(notetimer);
  $("toast").textContent = text;
  hide("toast",false);
  notetimer = setTimeout(()=>hide("toast",true),4000);
}
function dialog(title,html) {
  $("dialogBody").innerHTML=`<h1>${clean(title)}</h1>`+html;
  if (!$("modal").open) $("modal").showModal();
}
function fileDownload(filename,bytes,type="application/octet-stream") {
  const url=URL.createObjectURL(new Blob([bytes],{type}));
  const a=document.createElement("a");
  a.href=url; a.download=filename; document.body.append(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
async function api(path,body) {
  const response=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json","X-Work-Key":data.nonce},body:JSON.stringify(body)});
  const result=await response.json();
  if(!response.ok) throw new Error(result.error || "工作台未能完成操作");
  return result;
}
function displayNames(count) {
  const split=$("split").checked;
  $("branch_dc_a").disabled=split;
  $("branch_dc_a").closest(".fieldrow").hidden=split;
  const countOK=validNumber(count,1,8)&&Number.isInteger(count);
  $("names").innerHTML=Array.from({length:countOK?count:0},(_,i)=>{
    const ch=state.channels[i]||{current_a:value("branch_dc_a")??0,signal:"CAN"};
    const field=`<label class="fieldrow">支路 ${i+1}<input data-name="${i}" maxlength="24" class="input" value="${clean(state.planNames[i]??"电机 "+(i+1))}"></label>`;
    if(!split) return field;
    return `<div class="channel">${field}<div class="between"><div class="number"><input type="number" min="0" max="200" step="any" aria-label="第 ${i+1} 路电流" data-amps="${i}" value="${clean(ch.current_a)}"><span>A</span></div>
      <select aria-label="第 ${i+1} 路信号" data-signal="${i}">${Object.keys(data.signal_hints).map(k=>`<option value="${k}" ${ch.signal===k?"selected":""}>${k==="POWER"?"仅供电":k}</option>`).join("")}</select></div></div>`;
  }).join("");
}
function channelsNow() {
  return all("#names [data-amps]").map((el,i)=>({current_a:el.value===""?null:Number(el.value),signal:all("#names [data-signal]")[i].value}));
}
function options() {
  if(state.mode==="plan") {
    const plan={mode:"plan",...Object.fromEntries(plans.map(([k])=>[k,value(k)])),labels:all("#names [data-name]").map(n=>n.value.trim())};
    if($("split").checked) {
      plan.channels=channelsNow();
      plan.branch_dc_a=0;
    }
    return plan;
  }
  const loads={},installation={};
  for (const [key,id] of [["branch_dc_a","dc"],["control_5v_a","aux"],...advanced.map(([k])=>[k,k])]) {
    if(value(id)!==null) (["bus_off_ohm","fuse_ambient_c"].includes(id)?installation:loads)[key]=value(id);
  }
  return {mode:state.mode,voltage:value("vin"),compact:data.roles.filter(ref=>$("port"+ref).value==="1"),
    loads,profile:$("profile").value,
    manual:state.manual.filter(ref=>Object.hasOwn(data.cases[state.mode+"000"].pins,ref)),
    smt:state.smt.filter(ref=>Object.hasOwn(data.cases[state.mode+"000"].pins,ref)),
    motor:$("motor").value,can:$("canEnd").value,installation};
}
function fromSpec(spec) {
  if(!spec || typeof spec!=="object") throw new Error("参数格式错误");
  if(spec.mode==="plan") {
    const allowed=["mode","labels","channels",...plans.map(([key])=>key)];
    if(Object.keys(spec).some(k=>!allowed.includes(k)) || !Number.isInteger(spec.branches) || !validNumber(spec.branches,1,8))
      throw new Error("通用规划需要 1 到 8 路");
    const target=clone(spec);
    if(target.labels===undefined||Array.isArray(target.labels)&&target.labels.length===0) target.labels=Array.from({length:target.branches},(_,i)=>"电机 "+(i+1));
    const error=validate(target);
    if(error) throw new Error(error);
    return target;
  }
  if(![2,4].includes(spec.branches)||!spec.connector_plan) throw new Error("只支持 D3 参数文件或通用规划");
  const target={...clone(data.base),mode:String(spec.branches),voltage:spec.voltage,profile:spec.assembly_profile,
    loads:spec.loads ?? {},installation:spec.installation??{},manual:spec.assembly?.manual_refs??[],smt:spec.assembly?.smt_refs??[]};
  target.motor=spec.connector_plan.motor.field_family;
  target.can=spec.connector_plan.can_in.field_family;
  target.compact=data.roles.filter((ref,i)=>spec.connector_plan[["control_5v","motor_io","adc"][i]].board_family===data.compact_codes[ref]);
  const baseline=toSpec(target);
  const canonical=x=>Array.isArray(x)?x.map(canonical):x!==null&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
  const original=clone(spec);
  if(original.installation && !Object.keys(original.installation).length) delete original.installation;
  if(JSON.stringify(canonical(original))!==JSON.stringify(canonical(baseline)))
    throw new Error("配置改变了固定脚序、电池、器件或其他未支持项。请核对原文件。");
  if(!Object.hasOwn(data.motors,target.motor)||!Object.hasOwn(data.can,target.can)||
    !["jlc_smt_mixed","hand_assembly","smt_only"].includes(target.profile)||
    Object.keys(target.loads).some(k=>!["branch_dc_a","control_5v_a",...advanced.slice(0,5).map(a=>a[0])].includes(k))||
    Object.keys(target.installation).some(k=>!["bus_off_ohm","fuse_ambient_c"].includes(k))) throw new Error("参数有本界面无法保留的内容，建议使用 draft.py");
  const allowed=data.cases[target.mode+"000"].rows.filter(r=>r.method!=="external_harness").map(r=>r.ref);
  if(!Array.isArray(target.smt)||!Array.isArray(target.manual)||[...target.smt,...target.manual].some(ref=>!allowed.includes(ref))||
    target.smt.some(ref=>data.tht.includes(ref))||new Set([...target.manual,...target.smt]).size!==target.smt.length+target.manual.length) throw new Error("工艺位号有误或重复");
  const error=validate(target);
  if(error) throw new Error(error);
  return target;
}
function renderSettings(o) {
  state.mode=o.mode;
  if(o.mode==="plan") {
    for(const [key] of plans) setValue(key,o[key]);
    state.planNames=[...o.labels];
    state.channels=clone(o.channels||[]);
    $("split").checked=!!o.channels;
    displayNames(o.branches);
  } else {
    state.manual=[...o.manual]; state.smt=[...o.smt];
    setValue("vin",o.voltage); setValue("dc",o.loads.branch_dc_a); setValue("aux",o.loads.control_5v_a);
    for(const [key] of advanced) setValue(key,o.loads[key]??o.installation[key]);
    for(const ref of data.roles) setValue("port"+ref,o.compact.includes(ref)?"1":"0");
    setValue("motor",o.motor); setValue("canEnd",o.can); setValue("profile",o.profile);
    $("advanced").open=advanced.some(([k])=>value(k)!==null);
  }
  state.filter="wires";
  state.error="";
  state.key="";
  toggleDetails(false,false);
  resetView();
  activatePage("design",false);
  refresh();
}
function showMode() {
  const plan=state.mode==="plan", dual=state.mode==="2";
  hide("planning",!plan); hide("fixed",plan);
  for (const k of ["viewActions","size"]) hide(k,!dual);
  toggleDetails(dual&&state.details,false);
  Sockets.paint($("socketFields"));
  hide("revision",plan);
  $("revision").textContent=dual?"D3K2":"D3";
  hide("wireTabs",plan);
  active("[data-mode]","mode",state.mode);
  $("designHeading").textContent=dual?"双路分电板":plan?"自定义电源规划":"四路原理图";
  $("back").textContent=dual?"返回板图":"返回设计";
  $("diagram").classList.toggle("alt",!dual);
  if(!dual) { hide("portGuide",true); hide("viewHint",true); hide("partBox",true); hide("lens",true); }
}
function fresh() {
  return state.mode==="plan"||state.key===state.mode+bits();
}
async function refresh() {
  showMode();
  const token=++state.token;
  const key=state.mode+bits();
  const plan=state.mode==="plan";
  hide("loading",true);
  hide("changes",true);
  meter();
  if(!plan && !data.cases[key]) {
    state.key=""; state.view=null; state.error="";
    hide("loading",false);
    $("diagram").replaceChildren(); hide("portGuide",true); hide("partBox",true); hide("lens",true);
    $("stats").replaceChildren(); $("tables").replaceChildren(); $("checkBody").replaceChildren();
    $("generate").disabled=true;
    if(state.page==="review") renderReview();
    try {
      const sample=await api("template",{mode:state.mode,bits:bits()});
      if(token!==state.token) return;
      data.cases[key]=sample;
    } catch(e) {
      if(token!==state.token) return;
      hide("loading",true);
      state.error="加载板座失败，请重试或重启工作台。";
      if(state.page==="review") renderReview();
      meter();
      return;
    }
    hide("loading",true);
  }
  const changed=state.key!==key||!state.view;
  state.key=key; state.view=plan?null:data.cases[key];
  state.error="";
  if(changed) {
    resetView();
    if(state.mode==="2") state.layer="ports";
    $("diagram").innerHTML=state.view?.svg||"";
    all("#diagram .part").forEach(g=>{g.setAttribute("tabindex","0");g.setAttribute("role","button");});
    if(state.mode==="2") drawView();
  }
  display();
}
function meter() {
  const o=options(), error=state.error||validate(o),plan=o.mode==="plan";
  hide("warning",!error); $("warning").textContent=error;
  if(!plan) {
    const limit=data.limits.motor_screen_a;
    const dc=o.loads.branch_dc_a, count=Number(o.mode);
    const total=dc===undefined?null:dc*count;
    $("meterText").textContent=(total===null?"未填":fmt(total)+" A")+" / "+limit+" A";
    $("bar").style.width=Math.min(100,Math.max(0,(total||0)/limit*100))+"%";
    $("bar").classList.toggle("invalid",(total||0)>limit);
    $("budgetTip").textContent=`按母线电流等分，每路上限 ${fmt(limit/count)} A`;
    $("allXh").textContent=o.compact.length===data.roles.length?"全部换端子":"全部换 XH";
  }
  if(state.exportSpec!==JSON.stringify(o)) hide("result",true);
  $("includes").textContent=plan?"电流预算 · 接线表 · 参数":(o.mode==="2"?"原理图 + PCB":"仅原理图")+" · 接线表 · 装配清单";
  $("generate").disabled=!!error||!fresh()||state.generating;
  $("csv").disabled=!!error||!fresh();
  $("how").disabled=!fresh();
  $("viewToggle").disabled=!fresh();
  $("save").disabled=!!error;
  $("generate").querySelector("span").textContent=state.generating?"正在生成…":plan?(overLimit(o)?"导出超额规划":"导出接线规划"):
    data.offline?"下载"+(o.mode==="2"?"嘉立创工程":"四路原理图"):(o.mode==="2"?"生成嘉立创工程":"生成四路原理图");
  const warn=!!error||overLimit(o)||(!plan && (o.voltage<28.029||o.compact.length>0));
  $("state").classList.toggle("warn",warn);
  $("state").querySelector("span").textContent=error?"请先修正参数":!fresh()?"正在更新插座…":statusFor(o);
}
function display() {
  meter();
  if(state.page==="review") renderReview();
  if(!fresh()||state.error) return;
  if(state.mode!=="2") flow();
  stats();
  if(state.page==="wiring") wiring();
  if(state.page==="checks") checks();
  if(state.selected&&!$("partBox").hidden) partDetails(state.selected);
}
