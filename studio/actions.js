/* 单文件版使用 Python 验过的原生模板。定制时仅改变工况标注与清单，不伪造原生验证记录。 */
function decoded(text) {
  const s=atob(text), out=new Uint8Array(s.length);
  for(let i=0;i<s.length;i++) out[i]=s.charCodeAt(i);
  return out;
}
async function offlineFiles(o) {
  const current=state.view;
  if(unchanged(o)) return decoded(current.download);
  return storedZip(await packageFiles(o,new Blob([decoded(current.project)])));
}
function setBusy(busy) {
  state.generating=busy;
  $("workspace").inert=busy;
  document.querySelector("header").inert=busy;
  document.querySelector(".settings").inert=busy;
  $("import").disabled=busy;
  meter();
}
async function generate() {
  const o=options(),err=validate(o);
  if(state.generating||!fresh()||err) return;
  hide("result",true);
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
        showResult(o,`<b>已请求下载 ZIP</b><span>解压后用嘉立创打开 project 下的 .eprj3</span>${unchanged(o)?"":"<span>自定义工况仅更新标注和清单</span>"}`);
      }
    } else {
      const result=await api("create",o);
      showResult(o,`<b>已生成 ${clean(result.entry)}</b><span title="${clean(result.folder)}">${clean(result.name)}</span>
        <div><button id="openDir" class="link">打开文件夹</button><button id="download" class="link">下载 ZIP</button></div>`);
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
function showResult(o,html) {
  state.exportSpec=JSON.stringify(o);
  $("result").innerHTML=html;
  hide("result",false);
}
function swapSockets(refs,value) {
  if(state.generating||state.mode==="plan") return;
  for(const ref of refs) setValue("port"+ref,value);
  if(state.page!=="design") activatePage("design",false);
  toggleDetails(false,false);
  refresh();
}
$("socketFields").onclick=e=>{
  const button=e.target.closest("[data-ref-port]");
  if(button&&(button.getAttribute("aria-pressed")!=="true"||state.error))
    swapSockets([button.dataset.refPort],button.dataset.choice);
};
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
$("help").onclick=()=>state.page==="review"?reviewHelp():dialog("使用分电板助手",`<p>点插座旁的 XH 或端子，直接看脚序和待核料号。点“${data.offline?"下载":"生成"}嘉立创工程”会一起导出接线表和装配清单。电流未知可以留空。</p>
  <p>双路含 PCB，四路只有原理图和清单。通用规划只计算电流和接线。旧板从“已有板复核”打开，文件只读。</p>
  <p class="alert">换座后请核对插头方向、孔位，在嘉立创重铺铜并运行 DRC。保护和载流能力未经实测。</p>`);
$("allXh").onclick=()=>swapSockets(data.roles,bits()==="111"?"0":"1");
all("[data-page]").forEach(el=>el.onclick=()=>activatePage(el.dataset.page));
all("[data-filter]").forEach(el=>el.onclick=()=>{state.filter=el.dataset.filter;wiring();});
all("[data-mode]").forEach(el=>el.onclick=()=>{
  const mode=el.dataset.mode;
  if(mode===state.mode) return;
  state.mode=mode; state.filter="wires";
  toggleDetails(false,false); resetView(); activatePage("design",false);refresh();
});
$("reset").onclick=()=>{
  const o=state.mode==="plan"?clone(data.plan):{...clone(data.base),mode:state.mode};
  renderSettings(o);message("已恢复当前方案默认参数");
};
$("checkLink").onclick=()=>activatePage(state.page==="checks"?"design":"checks");
$("wireBack").onclick=$("back").onclick=()=>activatePage("design");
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
  display();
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
