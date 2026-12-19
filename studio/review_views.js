"use strict";
// 复核板图只使用解析后的数值坐标，原始文件中的文本不作为标记或脚本运行。
function boundsOf(board) {
  const pts=board.parts.flatMap(p=>p.pins.length?p.pins:[p]);
  const box=board.layout.outline;
  return box||[Math.min(...pts.map(p=>p.x))-4,Math.min(...pts.map(p=>p.y))-4,
    Math.max(...pts.map(p=>p.x))-Math.min(...pts.map(p=>p.x))+8,Math.max(...pts.map(p=>p.y))-Math.min(...pts.map(p=>p.y))+8];
}
function reviewMap(board,options={}) {
  if(!board.layout) return rvAny("四路仅有原理图，以下为按位号和引脚的逻辑对照。");
  const {base,ref,focus=[],old=[],net="",diff=false}=options;
  const bs=[boundsOf(board),...(base?.layout?[boundsOf(base)]:[])];
  const xmin=Math.min(...bs.map(b=>b[0])),ymin=Math.min(...bs.map(b=>b[1]));
  const xmax=Math.max(...bs.map(b=>b[0]+b[2])),ymax=Math.max(...bs.map(b=>b[1]+b[3]));
  const width=xmax-xmin,height=ymax-ymin;
  const selected=[board,base].filter(x=>x?.layout).map(x=>rvPart(ref,x)).filter(Boolean);
  const points=[...selected.flatMap(p=>p.pins.length?p.pins:[p]),...(options.paths||[]).flatMap(p=>p.points.map(([x,y])=>({x,y})))];
  let box=[xmin-3,-ymax-3,width+6,height+6];
  if(rv.zoom&&points.length) {
    const xs=points.map(x=>x.x),ys=points.map(x=>x.y);
    const x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
    const margin=Math.max(6,Math.min(width,height)*.09);
    box=[x-margin,-y-h-margin,w+2*margin,h+2*margin];
  }
  const showOld=!!base?.layout&&rv.overlay!=="new";
  const showNew=!showOld||rv.overlay!=="old";
  const num=n=>+n.toFixed(4);
  const draw=(b,previous=false)=>{
    const [x,y,w,h]=boundsOf(b);
    const under=previous&&showNew;
    const main=previous?"#ff996a":"#64eed2";
    const act=new Set(previous?old:focus);
    const tracks=b.layout.tracks.map(([layer,name,x1,y1,x2,y2,d])=>{
      const bright=net&&net===name;
      const c=bright?"#f3ff77":previous?"#e47b56":layer===1?"#43a88d":"#6099c2";
      return `<path d="M${x1} ${-y1}L${x2} ${-y2}" stroke="${c}" stroke-width="${d}" opacity="${bright?.94:net?.13:under?.48:.55}"/>`;
    }).join("");
    const holes=b.layout.holes.map(([a,b,w,h])=>`<circle cx="${a}" cy="${-b}" r="${Math.min(w,h)/2}" fill="#101f2b" stroke="#789799" stroke-width=".15"/>`).join("");
    const vias=b.layout.vias.map(([a,b,hole,d,network])=>`<circle cx="${a}" cy="${-b}" r="${(d+hole)/4}" stroke="${net===network?"#f3ff77":"#91a396"}" stroke-width="${(d-hole)/2}" fill="#153436"/>`).join("");
    const parts=b.parts.map(p=>{
      const marked=act.has(p.ref),hot=ref===p.ref,bright=hot||marked,visible=!under||bright;
      if(!visible) return "";
      const color=hot&&!previous?"#e9ff74":main;
      const pads=p.pins.map(t=>{
        const fill=net&&net===t.net?"#f3ff77":bright?color:previous?"#b0846f":"#cfc7a1";
        const r=t.shape==="RECT"?0:Math.min(t.w,t.h)/2;
        return `<rect x="${num(t.x-t.w/2)}" y="${num(-t.y-t.h/2)}" width="${t.w}" height="${t.h}" rx="${r}" fill="${fill}"/>${t.drill?`<circle cx="${t.x}" cy="${-t.y}" r="${t.drill/2}" fill="#142831"/>`:""}`;
      }).join("");
      const left=Math.min(p.x,...p.pins.map(t=>t.x-t.w/2))-.55;
      const right=Math.max(p.x,...p.pins.map(t=>t.x+t.w/2))+.55;
      const top=-Math.max(p.y,...p.pins.map(t=>t.y+t.h/2))-.55;
      const bottom=-Math.min(p.y,...p.pins.map(t=>t.y-t.h/2))+.55;
      const showLabel=!under&&(b.parts.length<140||bright||rv.zoom);
      const size=hot?1.95:marked?1.65:1.35;
      const labelY=options.paths?.length&&marked?(top+bottom)/2+.4:top-.32;
      return `<g data-map-ref="${clean(p.ref)}" class="mapPart" opacity="${bright?1:net?.58:.92}">
        <title>${clean(p.ref+" · "+p.item)}</title>
        <rect x="${left}" y="${top}" width="${right-left}" height="${bottom-top}" rx=".5" fill="${bright?color:"#123f3c"}" fill-opacity="${bright?.22:.38}" stroke="${bright?color:"#62877e"}" stroke-width="${bright?.35:.11}" ${previous?'stroke-dasharray=".7 .4"':""}/>
        ${pads}${showLabel?`<text x="${(left+right)/2}" y="${labelY}" font-size="${size}" stroke="#153c36" stroke-width=".52" paint-order="stroke" text-anchor="middle" fill="${bright?color:"#e4fbf2"}">${clean(p.ref)}</text>`:""}</g>`;
    }).join("");
    return `<rect x="${x}" y="${-y-h}" width="${w}" height="${h}" rx="1.1" stroke="${previous?"#e49a69":"#579487"}" fill="${previous||!showOld?"#13453e":"none"}" stroke-width=".28"/><g stroke-linecap="round">${tracks}</g>${holes}${vias}${parts}`;
  };
  const traces=(options.paths||[]).map((p,i)=>`<polyline points="${p.points.map(([x,y])=>x+","+(-y)).join(" ")}" fill="none" stroke="${i?"#ffa856":"#80fff3"}" stroke-width="0.32" stroke-linejoin="round" stroke-linecap="round" pointer-events="none"/>`).join("");
  return `<div class="mapBoard"><svg viewBox="${box.join(" ")}" aria-label="焊盘、孔位与直线走线定位图">${showOld?draw(base,true):""}${showNew?draw(board):""}${traces}</svg></div>`;
}
function mapClick(callback) {
  const target=$("rvBody").querySelector(".mapBoard");
  if(target) target.onclick=e=>{const p=e.target.closest("[data-map-ref]");if(p) callback(p.dataset.mapRef);};
}
function materialRows() {
  return rv.board.parts.map(p=>{
    const proposed=rv.proposals.get(p.ref);
    const m=Review.material(p,proposed,evd.catalog);
    return {p,m,reviewed:rv.marks.has(rvManualMark(p,m)),proposed:!!proposed};
  });
}
function loadProposals(raw,source) {
  const next=Review.readBOM(raw,rv.board);
  rv.proposals=next;rv.provenance=source;
  rv.onlyIssues=false;rv.filter="";
  const results=materialRows().filter(x=>x.proposed);
  const x=results.find(x=>x.m.conflicts.length)||results[0];
  rv.part=x.p.ref;rv.zoom=false;
  rv.history.push({action:"核料",source,conflicts:results.filter(x=>x.m.conflicts.length).map(x=>x.p.ref),count:results.length});
}
function renderMaterials() {
  const results=materialRows(),errors=results.filter(x=>x.m.conflicts.length),missing=results.filter(x=>x.proposed&&x.m.pending.length);
  const select=results.find(x=>x.p.ref===rv.part)||results[0];rv.part=select.p.ref;
  const {p,m,reviewed}=select;
  const same=results.filter(x=>m.code?m.code===x.m.code:m.mpn?m.mpn===x.m.mpn:p.ref===x.p.ref).map(x=>x.p.ref);
  const itemTitle=p.title&&p.title!==p.item?p.title+" · "+p.item:p.item;
  const original=rv.source!==null;
  const currentLabel=!rv.proposals.size?"当前工程":rv.provenance+" · "+rv.proposals.size+" 项";
  const proposals=rv.proposals.size?`<div class="rvReviewStatus"><span>${clean(currentLabel)}</span>${rvPill(errors.length+" 冲突",errors.length?"red":"")}${rvPill(missing.length+" 待核","amber")}${rvBtn("rvClearBom","撤下对照表","link")}</div>`:"";
  const err=m.conflicts.length?`<div class="rvConflict"><b>${clean(p.ref)} 规格冲突</b>${m.conflicts.map(x=>"<p>"+clean(x)+"</p>").join("")}</div>`:"";
  const facts=p.spec?Object.entries(p.spec).map(([key,value])=>rvPill(key+" "+value)).join(""):"";
  const nets=p.pins.map(x=>`<button class="rvSignal ${rv.net&&x.net===rv.net?"selected":""}" data-show-net="${clean(x.net)}" ${!x.net?"disabled":""}>${clean(x.no)} · ${clean(x.net||"未知")}</button>`).join("");
  const status=select.proposed?`<p>对照表填写　<b>${clean(m.code||"缺料号")}</b>　${clean(m.mpn||"无型号")}</p>`:"";
  const detail=`<div class="rvPartDetail"><div class="rvTools"><h2>${clean(p.ref)} · ${clean(itemTitle)}</h2>
     <label class="rvCheck"><input type="checkbox" id="rvMark" ${reviewed?"checked":""}>已阅</label></div>
    <p>设计候选　<b>${clean(p.code||"无编号")}</b>　${clean(p.mpn||"无型号")} · ${clean(p.pkg||"未知封装")} ${clean(p.method)}</p>
    ${status}${err}<div class="rvTags">${facts}</div>
    <small>${clean([...m.pending,...(p.notes||[])].join(" · ")||"仅所列字段相符，仍需核对数据手册。")}</small>
    <div class="rvTags">${nets}</div></div>`;
  $("rvBody").innerHTML=`<div class="rvList"><div class="rvListTop"><div class="rvTools">
      <h2>物料清单 · ${results.length}</h2>${rvBtn("rvBomIn","导入 BOM")}
    </div><div class="rvSearch">${icon("lens")}<input type="search" id="rvFind" value="${clean(rv.filter)}" placeholder="搜索位号、规格、料号或网络" aria-label="查找物料"></div>
    <div class="rvTools"><label class="rvCheck"><input type="checkbox" id="rvOnly" ${rv.onlyIssues?"checked":""}>只看冲突</label>
    ${!original?rvBtn("rvBadBom","试一次错料","link"):""}<small id="rvFound"></small></div>${proposals}</div><div id="rvRows"></div></div>
    <div class="rvPartStage">
    <div class="rvTools"><span class="rvGroup">${select.proposed?"按对照料号分组":"同料"} ${same.length} 件　${same.slice(0,14).map(id=>`<button class="link" data-twin="${clean(id)}">${clean(id)}</button>`).join("")}</span>
    <div class="rvButtons">${rv.board.layout?rvBtn("rvZoom",rv.zoom?"看整板":"放大定位"):""}${!original&&rv.board.layout?rvBtn("rvJump","去设计台"):""}</div></div>
    ${reviewMap(rv.board,{ref:p.ref,focus:same,net:rv.net})}${detail}</div>`;
  const choose=ref=>{rv.part=ref;rv.net="";renderReview();};
  const list=()=>{
    const q=rv.filter.toLowerCase().trim();
    const items=results.filter(({p,m})=>(!rv.onlyIssues||m.conflicts.length)&&
      [p.ref,p.item,p.pkg,p.mpn,p.code,m.code,m.mpn,p.method,...p.pins.map(x=>x.net)].join(" ").toLowerCase().includes(q));
    $("rvFound").textContent=items.length+" 项";
    $("rvRows").innerHTML=items.length?items.map(({p,m,reviewed,proposed})=>`<button data-locate="${clean(p.ref)}" class="rvLocate ${p.ref===rv.part?"current":""}">
      <b>${clean(p.ref)}</b><span>${clean(p.item||p.pkg)}<small>${clean(m.code||m.mpn||p.pkg||"待核")}</small></span>
      ${m.conflicts.length?rvPill("冲突","red"):proposed&&m.pending.length?rvPill("待核","amber"):reviewed?rvPill("已阅"):rvPill(proposed?"字段相符":p.method||"板上","gray")}</button>`).join(""):rvAny("没有符合条件的物料");
    all("#rvRows [data-locate]").forEach(el=>el.onclick=()=>choose(el.dataset.locate));
  };
  list();
  const sel=$("rvRows").querySelector(".current");
  if(sel) $("rvRows").scrollTop=Math.max(0,sel.offsetTop-$("rvRows").clientHeight*.45);
  $("rvFind").oninput=e=>{rv.filter=e.target.value;list();};
  $("rvFind").onkeydown=e=>{if(e.key==="Enter") $("rvRows").querySelector("button")?.click();};
  $("rvOnly").onchange=e=>{rv.onlyIssues=e.target.checked;list();};
  $("rvMark").onchange=e=>{const key=rvManualMark(p,m);if(e.target.checked) rv.marks.add(key);else rv.marks.delete(key);renderReview();};
  rvOn("rvJump",()=>{activatePage("design");home();state.layer="assembly";state.net="all";partDetails(p.ref);});
  rvOn("rvZoom",()=>{rv.zoom=!rv.zoom;renderReview();});
  rvOn("rvBadBom",()=>{
    if(rv.proposals.size&&!rv.savedBom&&rv.provenance!=="错料样例") rv.savedBom=[rv.proposals,rv.provenance];
    loadProposals(evd.conflict,"错料样例");renderReview();
  });
  if(rv.savedBom&&$("rvClearBom")) $("rvClearBom").textContent="恢复我的清单";
  rvOn("rvClearBom",()=>{
    [rv.proposals,rv.provenance]=rv.savedBom||[new Map(),""];
    rv.savedBom=null;rv.onlyIssues=false;rv.history.push({action:"撤下物料表",source:rv.provenance||"当前工程"});renderReview();
  });
  rvOn("rvBomIn",()=>pickLocal("bom",".csv"));
  all("[data-twin]").forEach(el=>el.onclick=()=>choose(el.dataset.twin));
  all("[data-show-net]").forEach(el=>el.onclick=()=>{rv.net=rv.net===el.dataset.showNet?"":el.dataset.showNet;renderReview();});
  mapClick(ref=>{rv.filter="";rv.onlyIssues=false;choose(ref);});
}
function renderChanges() {
  const a=rv.base,b=rv.board,change=Review.delta(a,b);
  const common=change.changed.map(x=>x.ref),refs=[...common,...change.added,...change.removed];
  if(!refs.includes(rv.diffRef)) rv.diffRef=refs[0]||"";
  const ref=rv.diffRef,record=change.changed.find(x=>x.ref===ref);
  const before=rvPart(ref,a),after=rvPart(ref,b),physical=change.geometry!==null;
  const label=x=>change.added.includes(x)?"新增":change.removed.includes(x)?"删除":"修改";
  const diffRow=({name,from,to,unit})=>`<div class="rvChange"><small>${clean(name)} ${clean(unit)}</small>
    <div><del>${clean(from===""?"—":from)}</del> <span>→</span> <b>${clean(to===""?"—":to)}</b></div></div>`;
  const header=`<div class="rvVersions"><div><b>A</b><span>${clean(a.name)}</span></div>${icon("arrow")}<div><b>B</b><span>${clean(b.name)}</span></div></div>`;
  const badges=`<div class="rvTotals">${[["新增",change.added.length],["移除",change.removed.length],["修改",common.length],["改网",change.rewired]].map(([n,v])=>`<div><b>${v}</b><small>${n}</small></div>`).join("")}</div>`;
  const geom=physical?`<p class="rvCounts">直线铜段 +${change.geometry.tracks.plus} / −${change.geometry.tracks.minus}　过孔 +${change.geometry.vias.plus} / −${change.geometry.vias.minus}　机械孔 +${change.geometry.holes.plus} / −${change.geometry.holes.minus}</p>`:"";
  const original=!!rv.source;
  const quantities=change.quantities.map(r=>`<div class="rvQty"><span>${clean(r.item||r.pkg)} <small>${clean(r.code||r.mpn||r.method)}</small></span><b>${r.before.length} → ${r.after.length}</b></div>`).join("");
  const isSocket=physical&&before?.pins.length>=2&&after?.pins.length>=2&&/^(?:J|P|CN)\d/.test(ref);
  const pitchOf=p=>Math.hypot(p.pins[0].x-p.pins[1].x,p.pins[0].y-p.pins[1].y);
  const pitchChange=isSocket&&Math.abs(pitchOf(before)-pitchOf(after))>.0005?
    `<div class="rvPitch"><small>${clean(ref)}　前两脚中心距</small><strong>${pitchOf(before).toFixed(2)} → ${pitchOf(after).toFixed(2)} mm</strong></div>`:"";
  const switcher=physical?`<div class="segmented">${[["old","原版 A"],["both","叠加"],["new","新版 B"]].map(([k,n])=>`<button data-compare="${k}" class="${rv.overlay===k?"active":""}">${n}</button>`).join("")}</div>`:"";
  const logical=()=>`<div class="rvLogic"><h2>支路与脚序</h2><p>至少一版没有 PCB，仅比较逻辑和物料。</p>${b.parts.filter(p=>p.motor).map(p=>`<div class="rvLogicRow"><b>${p.ref}</b>${p.pins.map(t=>rvPill(t.no+" "+t.net,"gray")).join("")}${rvPill(change.added.includes(p.ref)?"新增":common.includes(p.ref)?"有改动":"保留")}</div>`).join("")}</div>`;
  $("rvBody").innerHTML=`<div class="rvDiffStage">
    <div class="rvTools">${header}<div class="rvButtons">${rvBtn("rvFreeze","把当前设为 A")}${!original?rvBtn("rvDefaultBase","恢复默认 A","link"):""}</div></div>
    <div class="rvTools">${switcher}<div class="rvButtons">
    ${!original&&state.mode==="2"?rvBtn("rvSwap","J8 换成 "+(options().compact.includes("J8")?"5.08 mm":"XH"),"outline demo"):""}
    ${!original?rvBtn("rvSwitch",state.mode==="2"?"改为四路":"回到双路"):""}
    ${physical&&ref?rvBtn("rvFocus",rv.zoom?"看整板":"放大 "+ref):""}</div></div>
    ${physical?reviewMap(b,{base:a,ref,focus:[...common,...change.added],old:[...common,...change.removed],diff:true}):logical()}
    <div class="rvTools"><span class="rvLegend">${physical?"<i></i>原版 A　<i></i>新版 B　<i></i>选中位号":"四路尚无 PCB，不能推断铜层或承载能力"}</span>${geom}</div>
    </div>
    <div class="rvRail">${badges}<p>保留 ${change.commonPins} 个同网引脚，新增 ${change.addedPins} 个，移除 ${change.removedPins} 个。</p>
      ${pitchChange}${quantities&&!physical?`<div class="rvBlock"><h3>物料数量</h3>${quantities}</div>`:""}
      <div class="rvTags">${refs.map(x=>`<button class="rvSignal ${x===ref?"selected":""}" data-difference="${clean(x)}">${clean(x)} · ${label(x)}</button>`).join("")}</div>
      ${!refs.length&&!change.config.length?rvAny(original?"用上方的“打开 PCB”读取另一版。首张板已自动保留为 A。":"试试把 J8 换成 XH，或改成四路。系统会保留左边的 A 版本用于逐项核对。","选定字段暂时一致"):""}
      ${ref?`<div class="rvBlock"><h2>${clean(ref)} · ${label(ref)}</h2>
      ${record?record.details.map(diffRow).join(""):`<p>${clean((before||after).item)} · ${clean((before||after).pkg)}</p><p>${clean((before||after).pins.map(t=>t.no+" "+t.net).join(" / "))}</p>`}</div>`:""}
      ${quantities&&physical?`<div class="rvBlock"><h3>物料数量</h3>${quantities}</div>`:""}
      ${change.config.length?'<div class="rvBlock"><h3>参数变化</h3>'+change.config.map(diffRow).join("")+"</div>":""}
      <div class="rvBlock"><small>比较范围含位号、网络、封装与已支持的几何字段，跳过泪滴和铺铜区域。换座后请重新铺铜并运行原生 DRC。</small></div>
    </div>`;
  rvOn("rvFreeze",()=>{rv.base=b;rv.zoom=false;rv.overlay="both";if(!original) rv.designBase=b;renderReview();message("已保留当前版本为 A");});
  rvOn("rvDefaultBase",()=>{rv.designBase=rv.base=designReview(data.cases["2000"],data.base,true);rv.zoom=false;renderReview();});
  rvOn("rvSwap",()=>{const s=$("portJ8");s.value=s.value==="1"?"0":"1";rv.diffRef="J8";rv.zoom=true;refresh();});
  rvOn("rvSwitch",()=>{state.mode=state.mode==="2"?"4":"2";state.filter="wires";rv.zoom=false;refresh();});
  rvOn("rvFocus",()=>{rv.zoom=!rv.zoom;renderReview();});
  all("[data-compare]").forEach(el=>el.onclick=()=>{rv.overlay=el.dataset.compare;renderReview();});
  all("[data-difference]").forEach(el=>el.onclick=()=>{rv.diffRef=el.dataset.difference;renderReview();});
  mapClick(x=>{if(refs.includes(x)) {rv.diffRef=x;renderReview();}else message(x+" 在比较字段中没有变化");});
}
