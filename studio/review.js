"use strict";
// 内置板跟随设计台。用户打开的 PCB 和选料表只在本页内存中读取，永不进入生成工程。
const rv={tab:"cable",ref:"J3",part:"C1",source:null,board:null,base:null,designBase:null,
  harness:new Map(),proposals:new Map(),provenance:"",marks:new Set(),filter:"",onlyIssues:false,
  diffRef:"",overlay:"both",zoom:false,comparison:null,savedDesign:null,epoch:0,working:false,history:[]};
const evd=data.review;
const boardCache=new WeakMap();
const rvBtn=(key,label,style="outline")=>`<button class="${style}" id="${key}">${clean(label)}</button>`;
const rvPill=(content,style="")=>`<span class="rvPill ${style}">${clean(content)}</span>`;
const rvOn=(id,fn)=>{if($(id)) $(id).onclick=fn;};
const rvOption=(id,name,current)=>`<option value="${clean(id)}" ${id===current?"selected":""}>${clean(name)}</option>`;
const rvPart=(ref,list=rv.board)=>list.parts.find(p=>p.ref===ref);
const pinCount=board=>board.parts.reduce((n,p)=>n+p.pins.length,0);
const roomForCable=p=>p.pins.length>=1&&p.pins.length<=32;
const rvWireKey=p=>JSON.stringify([p.ref,p.pins.map(x=>[x.no,x.net]),p.pkg,p.end]);
const rvManualMark=(p,m)=>JSON.stringify([p.ref,p.item,p.pkg,p.method,p.code,p.mpn,m.code,m.mpn]);
const rvAny=(caption,title="")=>`<div class="rvEmpty">${title?"<h2>"+clean(title)+"</h2>":""}<p>${clean(caption)}</p></div>`;
function designReview(view,o,initial=false) {
  if(!view) return null;
  if(!boardCache.has(view)&&view.board_source) boardCache.set(view,readNative(view.board_source));
  const raw=boardCache.get(view),index=new Map(raw?.parts.map(p=>[p.ref,p]));
  const parts=view.rows.map(r=>{
    const ref=r.ref,body=index.get(ref),motor=/^J[3456]$/.test(ref);
    const pins=view.pins[ref].map((net,i)=>{
      const pad=body?.pins.find(p=>p.no===String(i+1));
      if(body&&(!pad||pad.net!==net)) throw Error(ref+"."+(i+1)+" 原理图与板图网名不符");
      const role=motor&&/^PWR_[1-4]$/.test(net)?"VCC":ref==="J1"&&net==="RAW"?"VBAT+":net==="CTRL5"?"5V":net;
      return {...pad,no:String(i+1),net,role};
    });
    const process=initial?(r.method.startsWith("jlc_smt")?"smt":r.method==="external_harness"?"external":"hand"):method(r);
    return {...body,ref,motor,pins,item:r.item,pkg:r.package,code:r.supplier_part,mpn:r.manufacturer_part,
      method:methodLabels[process],spec:evd.specs[ref],end:portTarget(ref,o),title:data.titles[ref]||r.item,notes:r.risks};
  });
  const options={"支路数":o.mode,"电压 V":o.voltage,"装配策略":o.profile,...o.loads,...o.installation};
  const name=(o.mode==="2"?"D3K2 · 双路 PCB":"D3 · 四路原理图")+(o.compact.length?" · "+o.compact.join("/")+" XH":"");
  return {source:"design",name,parts,layout:raw?.layout,options,warnings:[],settings:clone(o)};
}
function activeDesign() {
  return fresh()&&!state.error&&state.mode!=="plan"?designReview(state.view,options()):null;
}
function resetReviewData() {
  Object.assign(rv,{harness:new Map(),proposals:new Map(),provenance:"",marks:new Set(),onlyIssues:false,
    filter:"",zoom:false,overlay:"both",diffRef:"",history:[],net:"",shunt:"",monitor:"",traceRef:"",savedBom:null,beforeDemo:null});
}
function returnToDesign() {
  if(rv.source) {
    rv.source=null;rv.base=rv.designBase;
    resetReviewData();
    if(rv.savedDesign) Object.assign(rv,rv.savedDesign);
    rv.savedDesign=null;
  }
}
function openReview(tab,ref) {
  returnToDesign();
  rv.tab=tab;rv.filter="";rv.onlyIssues=false;
  if(tab==="cable") rv.ref=ref;
  else rv.part=ref;
  activatePage("review");
}
function renderReview() {
  const stamp=++rv.epoch;
  active("[data-review]","review",rv.tab);
  $("rvBadge").innerHTML=icon(rv.source?"in":"board");
  hide("rvImport",!rv.source);
  $("rvSave").disabled=true;
  let board;
  try {
    board=rv.source||activeDesign();
    if(!rv.designBase) rv.designBase=designReview(data.cases["2000"],data.base,true);
  } catch(e) { $("rvBody").innerHTML=rvAny(e.message,"板图一致性检查未通过");return; }
  rv.board=board;
  if(!board) {
    $("rvName").textContent="已有板复核";$("rvCount").textContent="支持含内嵌封装的 .epcb2";
    $("rvBody").innerHTML=rvAny(state.mode==="plan"?"通用规划只有电流和信号预算。可以打开自己的 .epcb2 或使用双路 PCB。":state.error||"正在读取板图…","选择一份设计");
    $("rvFoot").innerHTML=rvBtn("rvGo","返回设计台","link");rvOn("rvGo",()=>activatePage("design"));return;
  }
  if(!rv.base) rv.base=rv.designBase;
  const original=rv.source!==null;
  $("rvName").textContent=board.name;
  $("rvName").title=board.name;
  $("rvCount").textContent=board.parts.length+" 个位号 · "+pinCount(board)+" 个脚"+(original?" · 只读":" · 跟随设计台");
  $("rvImport").innerHTML=original?`<span>正在复核本地副本。${clean(board.warnings.join("。"))}</span>${rvBtn("rvExit","回到设计台数据","link")}`:"";
  rvOn("rvExit",()=>{returnToDesign();renderReview();});
  const warning=original?"":validate(options());
  $("rvFoot").innerHTML=`<span class="${warning?"rvWarning":""}">${icon("info")}${clean(warning||"文件只在本机读取。参数修改会同步到设计台，核线和对照表不会写回工程。")}</span>
    <div>${rvBtn("rvHelp","文件格式与范围","link")}${rvBtn("rvGo","返回设计台","link")}</div>`;
  rvOn("rvGo",()=>activatePage("design"));rvOn("rvHelp",reviewHelp);
  $("rvBody").className="rv"+rv.tab;
  if(rv.tab==="cable") renderCables();
  else if(rv.tab==="parts") renderMaterials();
  else if(rv.tab==="traces") renderTraces();
  else renderChanges();
  $("rvSave").disabled=!rv.board||rv.working||stamp!==rv.epoch;
}
function reviewHelp() {
  dialog("如何检查自己的板",`<h2>板图</h2><p>解压专业版工程，在 PCB 目录选 .epcb2。只读单板、顶面、未镜像、90° 倍数封装，支持矩形、椭圆或长圆焊盘。最多 12 MB、1500 位号、8192 焊盘。第一次打开作为 A，再打开另一张作为 B。</p>
    <p>比较位号、标值、封装、型号、脚号、网络、坐标、部分孔位及上下层直线段。未覆盖弧线、铜区、泪滴、丝印和完整板框。图形是定位示意，不能代替原生 DRC。</p>
    <h2>布线检查</h2><p>选择两脚采样电阻和同接两个网络的测量芯片。追踪两根顶层细线，要求线段在端点相接，最大宽度 0.30 mm。此项仅做几何初筛，未检查全部铜形、过孔桶和阻抗。轴向入盘只看水平或垂直且止于焊盘中心的直线。过孔检查按焊盘轮廓与孔环外径估算。</p>
    <h2>线束表</h2><p>先选位号，导出模板。用 UTF-8 CSV 或 JSON 数组列出设备脚号、设备信号和实际接到的板端脚号。缺线保留一行，接线脚号留空。板端与设备端的正视方向须对照厂家图纸确认。</p>
    <code>ref,device_pin,device_signal,board_pin<br>J3,3,CAN_L,4</code>
    <h2>物料表</h2><p>使用 ref,code,mpn 或本工具的生产清单。候选信息来自仓库中已保存的料库字段。内置设计按独立设计值核对 23 个阻容位号，陌生板按原有型号提示变化。未知料号留待查证。</p>
    <p>导出包附差异、逐针和物料核对结果。导入文件仅保留在当前页面内存中，关闭前请先保存。复核包与工程包分开下载。</p>`);
}
function pickLocal(kind,accept) {
  if(rv.working) return;
  const file=$("rvFile");
  file.accept=accept;file.value="";file.dataset.kind=kind;
  file.click();
}
function importBoard(raw,name) {
  const next=readNative(raw,name);
  if(!rv.source) {
    rv.savedDesign=Object.fromEntries(["ref","part","harness","proposals","provenance","marks","onlyIssues","filter","history","savedBom","beforeDemo","net","shunt","monitor","traceRef"].map(k=>[k,rv[k]]));
    rv.designBase=rv.base;
    rv.base=next;
  }
  resetReviewData();rv.source=next;
  rv.tab="diff";
  rv.ref=next.parts.find(p=>/^(J|P|CN)/i.test(p.ref)&&roomForCable(p))?.ref||"";
  rv.part=next.parts[0].ref;
}
function bindReview() {
  all("[data-review]").forEach(btn=>btn.onclick=()=>{rv.tab=btn.dataset.review;renderReview();});
  rvOn("rvLoad",()=>pickLocal("board",".epcb2"));
  rvOn("rvSave",exportReview);
  $("rvFile").onchange=async e=>{
    const f=e.target.files[0],kind=e.target.dataset.kind;
    if(!f) return;
    const epoch=rv.epoch;
    rv.working=true;$("rvSave").disabled=true;
    try {
      const max=kind==="board"?12582912:kind==="wire"?131072:1048576;
      if(f.size>max) throw Error("文件超过 "+max/1024+" KB，请检查选择");
      const raw=new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer());
      if(epoch!==rv.epoch||state.page!=="review") throw Error("当前页面已切换，请重新选择文件");
      if(kind==="board") {
        if(!/\.epcb2$/i.test(f.name)) throw Error("请选 .epcb2 板图，工程入口 .eprj3 需先打开对应目录");
        importBoard(raw,f.name);
      } else if(kind==="wire") {
        const p=rvPart(rv.ref),rows=Review.readHarness(raw,p);
        setCable(p,rows,f.name);rv.beforeDemo=null;
      } else {
        loadProposals(raw,f.name);rv.savedBom=null;
      }
      renderReview();message("已读取 "+f.name);
    } catch(err) {
      dialog("文件未载入","<p>"+clean(err.message)+"</p><p>保留之前的数据。请核对位号、脚号和文件格式。</p>");
    } finally {rv.working=false;$("rvSave").disabled=!rv.board;e.target.value="";}
  };
}
function defaultCable(p) {
  const signals=p.motor?evd.harness.MOTOR_4P:rv.source?null:({J2:["CAN_H","CAN_L","GND"],J8:["5V","GND"],J1:["VBAT+","GND"]})[p.ref];
  return {rows:Review.template(p,signals||p.pins.map(()=>"")),source:signals?"手写软件样例":"等待填写设备定义",direction:""};
}
function setCable(p,rows,source,direction="") {
  const report=Review.inspect(p,rows);
  rv.harness.set(rvWireKey(p),{rows,source,direction});
  rv.history.push({action:"核线",ref:p.ref,source,conflicts:report.conflicts,missing:report.missing,
    issues:report.rows.filter(r=>r.issue).map(r=>[r.board_pin,r.device_pin,r.issue])});
  if(rv.history.length>100) rv.history.shift();
}
const getCable=p=>rv.harness.get(rvWireKey(p))||defaultCable(p);
function strokeFor(value) {
  if(value==="CAN_L") return "#177bb3";
  if(value==="CAN_H") return "#8056c8";
  if(value==="GND") return "#385363";
  if(/^(?:V|PWR|RAW|5V|\+)/i.test(value)) return "#d07b0a";
  return "#00866d";
}
function renderCables() {
  const choices=rv.board.parts.filter(p=>roomForCable(p)&&(rv.source||p.ref.startsWith("J"))).sort((p,q)=>Review.sorted(p.ref,q.ref));
  if(!choices.length) {
    $("rvBody").innerHTML=rvAny("当前板没有 1 至 32 脚的接口。可继续查看物料和改版对照。");return;
  }
  const p=choices.find(p=>p.ref===rv.ref)||choices[0];
  rv.ref=p.ref;
  const c=getCable(p),result=Review.inspect(p,c.rows),errors=result.conflicts;
  const pitch=62, height=pitch*p.pins.length;
  const order=new Map(p.pins.map((k,i)=>[k.no,i]));
  const lines=result.rows.map((row,i)=>{
    const index=order.get(row.board_pin);
    if(index===undefined) return "";
    const a=(index+.5)*pitch,b=(i+.5)*pitch;
    const d=`M0 ${a} C 91 ${a} 109 ${b} 200 ${b}`;
    const color=row.issue?"#c04432":strokeFor(row.expected);
    return `<path d="${d}" stroke="#fff" stroke-width="9"/><path d="${d}" stroke="${color}" stroke-width="3.2" ${row.issue?'stroke-dasharray="7 5"':""}/>
      <circle cx="3" cy="${a}" r="4" fill="${color}"/><circle cx="197" cy="${b}" r="4" fill="${color}"/>`;
  }).join("");
  const left=p.pins.map(x=>`<div class="rvPin"><b>${clean(x.no)}</b><div><strong>${clean(x.net||"未命名")}</strong><small>${clean(x.role!==x.net&&x.role?x.role:descriptions[x.net]||"板端网络")}</small></div></div>`).join("");
  const right=result.rows.map((row,i)=>`<div class="rvPin device ${row.issue?"bad":""}">
    <label><span>接板脚</span><select data-link="${i}" aria-label="设备 ${clean(row.device_pin)} 接板脚">
    ${rvOption("","未接",row.board_pin)}${row.board_pin&&!order.has(row.board_pin)?rvOption(row.board_pin,row.board_pin,row.board_pin):""}${p.pins.map(x=>rvOption(x.no,x.no,row.board_pin)).join("")}</select></label>
    <b title="设备脚号">${clean(row.device_pin)}</b>
    <input data-signal-name="${i}" aria-label="设备脚 ${clean(row.device_pin)} 的定义" value="${clean(row.device_signal)}" maxlength="64" placeholder="填信号">
    <span>${clean(row.issue||"相符")}</span></div>`).join("");
  const label=errors?errors+" 处待处理":"逐针定义一致";
  const pinsPending=result.missing.length?"漏接板端 "+result.missing.join("、")+" 脚。":"";
  const reports=result.rows.filter(r=>r.issue).map(r=>`<div class="rvIssue"><b>${clean(p.ref)}.${clean(r.board_pin||"—")} → 设备 ${clean(r.device_pin)}</b><span>${clean(r.issue)}</span><small>应为 ${clean(r.expected||"待核")}，实际填入 ${clean(r.device_signal||"空")}</small></div>`).join("");
  $("rvBody").innerHTML=`<div class="rvMain">
    <div class="rvTools"><select id="rvConnector" aria-label="选择板端接口">${choices.map(x=>rvOption(x.ref,x.ref+" · "+(x.title||x.item||x.pkg),p.ref)).join("")}</select>
    <div class="rvButtons">${p.motor?rvBtn("rvMistake","试一次 CAN 反接","outline demo"):""}${rvBtn("rvRestore","恢复样例","link")}</div></div>
    <div class="rvWireTitle"><div><h2>板端 · ${clean(p.ref)}</h2><small>${clean(p.pkg||p.item)}</small></div>
      <div><h2>设备端 · ${p.pins.length} 针</h2><small>${clean(p.end||"自定义接线")}</small></div></div>
    <div class="rvWire"><div>${left}</div><svg viewBox="0 0 200 ${height}" height="${height}" width="100%" preserveAspectRatio="none" fill="none" aria-label="端子逐针连线">${lines}</svg><div>${right}</div></div>
    <div class="rvHint">${icon("pointer")}可修改右侧的板脚编号和设备信号。线条表示对应关系，方向以厂家图纸为准。</div>
    <div class="rvButtons rvBottom">${rvBtn("rvWireIn","导入线束表")}${rvBtn("rvWireOut","下载当前 CSV")}${rvBtn("rvWireJson","保存 JSON","link")}${rvBtn("rvWireBlank","空白模板","link")}</div>
    </div><div class="rvRail"><div class="rvResult ${errors?"error":""}">${icon(errors?"info":"check")}<span>${clean(label)}</span></div>
    <p>${clean(pinsPending)}${errors?"请核对标红的设备端子，断开所有电源后再查线。":"只核对了数据，接头朝向与实物导通仍要确认。"}</p>
    ${reports}
    <div class="rvBlock"><h3>核线依据</h3><p id="rvOrigin">${clean(c.source)}</p>
    <label>设备视角<select id="rvDirection">${[["","方向待确认"],["front","看插合面"],["back","看出线面"]].map(([v,n])=>rvOption(v,n,c.direction)).join("")}</select></label>
    <small>请按图纸上的脚号输入。改变视角不会自动反转电气脚号。</small></div>
    <div class="rvBlock"><h3>断电复核</h3><p>① 拔下电池和 USB，确认储能已释放。<br>② 离线逐根确认两端脚号和极性。<br>③ 检查相邻针短路和 CAN 双绞配对。</p></div></div>`;
  $("rvConnector").onchange=e=>{rv.ref=e.target.value;renderReview();};
  if(!p.motor&&!["J1","J2","J8"].includes(p.ref)||rv.source) $("rvRestore").textContent="清空定义";
  rvOn("rvMistake",()=>{
    if(c.source!=="错针样例 · CAN H/L 对调"&&rv.harness.has(rvWireKey(p))&&rv.beforeDemo?.key!==rvWireKey(p)) rv.beforeDemo={key:rvWireKey(p),data:c};
    const rows=Review.readHarness(evd.flipped.replaceAll("J3,",p.ref+","),p);
    setCable(p,rows,"错针样例 · CAN H/L 对调");renderReview();
  });
  const restore=rv.beforeDemo?.key===rvWireKey(p)&&c.source==="错针样例 · CAN H/L 对调";
  if(restore) $("rvRestore").textContent="返回我的定义";
  rvOn("rvRestore",()=>{
    const next=restore?rv.beforeDemo.data:defaultCable(p);
    setCable(p,next.rows,next.source,next.direction);rv.beforeDemo=null;renderReview();
  });
  rvOn("rvWireIn",()=>pickLocal("wire",".json,.csv"));
  rvOn("rvWireOut",()=>downloadCable(p,c.rows));
  rvOn("rvWireJson",()=>fileDownload("RoboPower_harness.json",JSON.stringify({rows:c.rows},null,2),"application/json"));
  rvOn("rvWireBlank",()=>downloadCable(p,Review.template(p,p.pins.map(()=>"")).map(row=>({...row,board_pin:""}))));
  $("rvDirection").onchange=e=>{setCable(p,c.rows,c.source,e.target.value);renderReview();};
  all("[data-link],[data-signal-name]",$("rvBody")).forEach(el=>el.onchange=()=>{
    const rows=clone(c.rows);
    if(el.dataset.link!==undefined) rows[+el.dataset.link].board_pin=el.value;
    else rows[+el.dataset.signalName].device_signal=el.value.trim();
    setCable(p,rows,"手工调整",c.direction);rv.beforeDemo=null;renderReview();
  });
}
