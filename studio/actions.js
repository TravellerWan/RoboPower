/* 单文件版使用 Python 验过的原生模板。定制时仅改变工况标注与清单，不伪造原生验证记录。 */
function decoded(text) {
  const s=atob(text), out=new Uint8Array(s.length);
  for(let i=0;i<s.length;i++) out[i]=s.charCodeAt(i);
  return out;
}
function storedZip(files) {
  const enc=new TextEncoder(), payload=[], directory=[];
  const lookup=Uint32Array.from({length:256},(_,index)=>{
    let v=index;
    for(let k=0;k<8;k++) v=v&1?0xedb88320^(v>>>1):v>>>1;
    return v>>>0;
  });
  let offset=0, size=0;
  const keys=Object.keys(files);
  for(const key of keys) {
    const name=enc.encode(key), src=typeof files[key]==="string"?enc.encode(files[key]):files[key];
    let crc=0xffffffff;
    for(const v of src) crc=(crc>>>8)^lookup[(crc^v)&255];
    const block=new Uint8Array(30), view=new DataView(block.buffer);
    view.setUint32(0,0x04034b50,true);
    view.setUint16(4,20,true); view.setUint16(6,2048,true);
    view.setUint16(12,33,true);
    view.setUint32(14,~crc,true);view.setUint32(18,src.length,true);
    view.setUint32(22,src.length,true);view.setUint16(26,name.length,true);
    payload.push(block,name,src);
    const index=new Uint8Array(46), iv=new DataView(index.buffer);
    iv.setUint32(0,0x02014b50,true);iv.setUint16(4,20,true);
    index.set(block.subarray(4),6);iv.setUint32(42,offset,true);
    directory.push(index,name);
    size+=index.length+name.length;
    offset+=block.length+name.length+src.length;
  }
  const end=new Uint8Array(22), ev=new DataView(end.buffer);
  ev.setUint32(0,0x06054b50,true);ev.setUint16(8,keys.length,true);ev.setUint16(10,keys.length,true);
  ev.setUint32(12,size,true);ev.setUint32(16,offset,true);
  return new Blob([...payload,...directory,end],{type:"application/zip"});
}
async function offlineFiles(o) {
  const current=state.view;
  if(unchanged(o)) return decoded(current.download);
  const files={
    "design_spec.json":JSON.stringify(toSpec(o),null,2),
    "wiring.csv":csvText(wireRows(o)),
    "production_review.csv":csvText(bomRows("all")),
    "smt_bom.csv":csvText(bomRows("smt")),
    "hand_assembly.csv":csvText(bomRows("hand")),
    "external_harness.csv":csvText(bomRows("external")),
    "READ_ME.md":`# RoboPower · D3 单文件工作台导出

请先解压完整目录，用嘉立创专业版打开 project 下的 .eprj3。${o.mode==="2"?"双路板含原理图、PCB、泪滴与双层地铜。":"本版仅有四路原理图和接线表。"}

本次输入工况为 ${o.voltage} V。${statusFor(o)} 电机合计按 4.5 A 筛查，5 V 控制输出按 0.60 A 筛查。
板端脚序见 wiring.csv。设备端需断电逐针核对。控制板与 USB 供电须防反灌，外接保险和 J9 制动吸收必须独立验证。
定制导出只调整输入工况文字和装配、接线清单。需要完整保护筛查与文件校验，可使用仓库中的 start_robopower.cmd 载入 design_spec.json 再生成。
换座或改板应重新在嘉立创中铺铜并运行 DRC。未经实物验证，禁止直接投产和带载。
`};
  if(o.mode==="2") {
    files["board.svg"]=current.svg;
    files["layout_check.json"]=JSON.stringify(current.layout_check,null,2);
  }
  const bytes=decoded(current.project);
  const unpacked=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  const contents=await new Response(unpacked).json();
  for(const [name,src] of Object.entries(contents)) {
    if(name.endsWith(".esch2")) {
      if(!src.includes("29.4 V   CASE")) throw new Error("原理图版本不匹配，请使用本地工作台");
      files[name]=src.replace("29.4 V   CASE",String(o.voltage)+" V   CASE");
    } else files[name]=src;
  }
  return storedZip(files);
}
function setBusy(busy) {
  state.generating=busy;
  $("workspace").inert=busy;
  document.querySelector(".settings").inert=busy;
  $("import").disabled=busy;
  meter();
}
async function generate() {
  const o=options(),err=validate(o);
  if(state.generating||!fresh()||err) return;
  setBusy(true);
  try {
    if(data.offline) {
      if(o.mode==="plan") {
        fileDownload("RoboPower_plan.zip",storedZip({"wiring_plan.csv":csvText(planRows(o)),"design_spec.json":JSON.stringify(o,null,2)}),"application/zip");
        message("已导出电流规划与参数");
      } else {
        const blob=await offlineFiles(o);
        const name="RoboPower_"+(o.mode==="2"?"D3K2":"D3")+"_"+o.mode+"ch_"+bits()+".zip";
        fileDownload(name,blob,"application/zip");
        dialog("工程包已生成",`<p>浏览器将下载 ${name}。解压整个目录，用嘉立创 EDA 专业版打开 project 文件夹里的 .eprj3。</p>
          <p>${o.mode==="2"?"包含原理图、PCB、接线表和工艺清单。":"四路包含原理图和接线清单，尚无四路 PCB。"}</p>
          ${unchanged(o)?"":"<p>单文件定制包调整了标注和清单。使用本地工作台载入 design_spec.json 可补全保护审查与文件校验。</p>"}
          <p class="alert">请在改板后重新铺铜并运行 DRC。未经实物验证。</p>`);
      }
    } else {
      const result=await api("create",o);
      const tip=result.kind==="plan"?"打开 wiring_plan.csv 查看分配结果。":"用嘉立创 EDA 专业版打开 project 下的 "+result.entry+"，请保留整个目录。";
      dialog("已生成到新目录",`<p>${clean(tip)}</p><code>${clean(result.folder)}</code>
        <p>${clean(result.status)}</p><div class="cols"><button id="openDir" class="outline">打开文件夹</button><button id="download" class="outline">下载 ZIP</button></div>`);
      $("openDir").onclick=async()=>{
        try {await api("open",{key:result.key});}
        catch(e) {dialog("文件夹位置",`<code>${clean(result.folder)}</code><p>${clean(e.message)}</p>`);}
      };
      $("download").onclick=async()=>{
        try {
          const res=await fetch("/zip/"+result.key);
          if(!res.ok) throw new Error("文件有变化，请重新生成");
          fileDownload(result.name+".zip",await res.blob(),"application/zip");
        } catch(e) {dialog("下载未完成","<p>"+clean(e.message)+"</p>");}
      };
    }
  } catch(e) {
    const reason=e instanceof TypeError?"工作台连接中断或浏览器不支持解压。请保存参数，再用 start_robopower.cmd 打开。":e.message;
    dialog("请检查参数","<p>"+clean(reason)+"</p>");
  } finally { setBusy(false); }
}
function socketPanel(open) {
  hide("sockets",!open);
  $("portToggle").classList.toggle("open",open);
  $("portToggle").setAttribute("aria-expanded",String(open));
  if(open) $("sockets").scrollIntoView({block:"nearest"});
}
function saveParameters() {
  const o=options(),error=validate(o);
  if(error) return message(error);
  fileDownload("RoboPower_parameters.json",JSON.stringify(toSpec(o),null,2),"application/json");
}
$("save").onclick=saveParameters;
$("import").onclick=()=>$("file").click();
$("file").onchange=async e=>{
  const file=e.target.files[0];
  if(!file) return;
  try {
    if(file.size>24576) throw new Error("请选择小于 24 KB 的参数 JSON");
    const next=fromSpec(JSON.parse((await file.text()).replace(/^\uFEFF/,"")));
    renderSettings(next); message("已载入 "+file.name);
  } catch(err) {dialog("无法载入","<p>"+clean(err.message)+"</p><p>原有设置已保留。</p>");}
  finally {e.target.value="";}
};
$("csv").onclick=()=>{
  const o=options();
  const error=validate(o);
  if(error) return message(error);
  if(!fresh()) return message("请等待模板加载完成");
  const rows=o.mode==="plan"?planRows(o):state.filter==="wires"?wireRows(o):bomRows(state.filter);
  fileDownload("RoboPower_"+(o.mode==="plan"?"plan":state.filter)+".csv",csvText(rows),"text/csv;charset=utf-8");
};
$("generate").onclick=generate;
$("modal").onclick=e=>{if(e.target===$("modal")&&e.offsetX<0) $("modal").close();};
$("close").onclick=()=>$("modal").close();
$("help").onclick=()=>state.page==="review"?reviewHelp():dialog("RoboPower 的主线",`<p><b>把机器人供电、负载和接口要求整理成可编辑的分电板工程，并把线束脚序和装配清单一起交付。</b></p>
  <h2>1　配置机器人需求</h2>
  <p>选择双路 PCB 模板，填写电池电压、电机每路电流和 5 V 控制板负载，再选电机/CAN 线束、控制接口板座和装配方式。默认板只是演示样例，换成自己的工况后再导出。</p>
  <h2>2　核对接口、线束和生产方式</h2>
  <p>看接口图可点板座查看脚序。打开“线束与生产”核对外部线怎么接，并把器件分到嘉立创 SMT、手焊或外接。改了板座后，重点确认孔位、线束端和物料定义都匹配。</p>
  <h2>3　导出并复核工程</h2>
  <p>点左下角生成/下载，得到可继续编辑的嘉立创 EDA 工程及配套清单。已有自己的 PCB 时，走“已有板复核”读取受支持的 .epcb2，做逐针核线、查料、改版或走线定位。</p>
  <p>${data.offline?"单文件版直接下载 ZIP。本地完整工作台还可生成详细评审文件。":"本机工作台会在 out 目录新建工程。"}本工具按模板和规则运行，不需要模型服务。</p>
  <p class="alert">已有板复核只覆盖受支持的 PCB 对象和检查项，完整 DRC 请在嘉立创 EDA 检查。载流、保护和布线结果属于设计筛查。器件尺寸、实板保护和温升仍须单独核实。</p>`);
$("portToggle").onclick=()=>socketPanel($("sockets").hidden);
$("allXh").onclick=()=>{
  const value=bits()==="111"?"0":"1";
  all("[data-port]").forEach(el=>el.value=value);
  refresh();
};
all("[data-page]").forEach(el=>el.onclick=()=>activatePage(el.dataset.page));
all("[data-filter]").forEach(el=>el.onclick=()=>{state.filter=el.dataset.filter;wiring();});
all("[data-mode]").forEach(el=>el.onclick=()=>{
  const mode=el.dataset.mode;
  if(mode===state.mode) return;
  state.mode=mode; state.filter="wires";
  resetView(); activatePage("design",false);refresh();
});
$("reset").onclick=()=>{
  const o=state.mode==="plan"?clone(data.plan):{...clone(data.base),mode:state.mode};
  renderSettings(o);socketPanel(false);message("已恢复当前方案默认参数");
};
$("checkLink").onclick=()=>activatePage(state.page==="checks"?"design":"checks");
$("back").onclick=()=>activatePage("design");
$("tables").onchange=applyMethod;
$("partBox").onchange=applyMethod;
document.querySelector(".settings").addEventListener("input",e=>{
  const el=e.target;
  if(el.tagName==="SELECT") return;
  if(el.id==="split") {
    if(!el.checked) state.channels=[];
    displayNames(value("branches"));
  }
  if(el.dataset.amps!==undefined) state.channels=channelsNow();
  if(el.id==="branches") displayNames(value("branches"));
  if(el.dataset.name!==undefined) state.planNames[Number(el.dataset.name)]=el.value;
  display();
});
document.querySelector(".settings").addEventListener("change",e=>{
  const el=e.target;
  if(el.tagName!=="SELECT") return;
  if(el.dataset.signal!==undefined) state.channels=channelsNow();
  if(el.dataset.port) refresh();
  else display();
});
bindView();
bindGuides();
bindReview();
$("kelvin").onclick=showKelvin;
renderSettings(data.plan);
renderSettings(clone(data.base));
if(!data.offline) {
  const ping=setInterval(async()=>{
    if(document.hidden) return;
    try {await api("ping",{});}
    catch(e) {clearInterval(ping);$("edition").textContent="请重启工作台";message("连接已断开，先保存参数再重新打开工作台");}
  },120000);
}
