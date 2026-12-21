"use strict";
// 父窗口继续负责画板操作。快捷键仅对当前扩展生效。
function setTheme(dark) {
  document.documentElement.dataset.theme=dark?"dark":"light";
  label("theme",dark?"sun":"moon","");
  $("theme").title=dark?"切换至浅色":"切换至深色";
  $("theme").setAttribute("aria-label",$("theme").title);
}
// 程序化选中不一定触发鼠标事件。当前板可见时复查选中集，不反复读取全部元件。
// 输入线序、搜索或试换时保持原内容。
let watchTimer=0,watchRunning=false,quietChecks=0,watchErrors=0;
const allowWatch=()=>!state.disposed&&!state.busy&&!state.stale&&state.page==="board"&&
  state.follow&&!state.focusSwap&&!document.hidden&&!$("finder").open&&state.board;
function updateSelectionWatch() {
  clearTimeout(watchTimer);
  if(!allowWatch()||watchRunning) return;
  const activeDelay=state.events?.selected?1250:750;
  watchTimer=setTimeout(checkSelection,quietChecks<12?activeDelay:quietChecks<40?1800:3000);
}
async function checkSelection() {
  if(!allowWatch()||watchRunning) return;
  const board=state.board;
  watchRunning=true;
  try {
    const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if(!allowWatch()||state.board!==board) return;
    if(!RoboBoard.sameDoc(doc,board.doc)) {
      markStale();render();notice("已切换文档，请点右上角刷新后继续");return;
    }
    const ids=await eda.pcb_SelectControl.getAllSelectedPrimitives_PrimitiveId();
    if(!allowWatch()||state.board!==board) return;
    watchErrors=0;
    const id=Array.isArray(ids)&&ids.length===1?ids[0]:"";
    if(id===state.seenId) {quietChecks++;return;}
    quietChecks=0;
    if(id&&currentPart()?.id!==id&&board.parts.some(part=>part.id===id)) {
      scheduleRead("select");
    } else state.seenId=id;
  } catch {
    if(allowWatch()&&state.board===board&&++watchErrors>=3) {
      state.follow=false;watchErrors=0;
      render();notice("选中信息暂时不可用，可点右上角刷新或重新开启跟随");
    }
  } finally {watchRunning=false;updateSelectionWatch();}
}
function resumeWatch() {
  quietChecks=0;updateSelectionWatch();
  if(allowWatch()&&!watchRunning) {
    clearTimeout(watchTimer);
    watchTimer=setTimeout(checkSelection,90);
  }
}
document.addEventListener("visibilitychange",resumeWatch);
window.addEventListener("focus",resumeWatch);
document.documentElement.addEventListener("pointerenter",resumeWatch);
$("finder").addEventListener("close",updateSelectionWatch);
function scheduleRead(source) {
  if(state.disposed||(source==="select"&&(!state.follow||state.page!=="board"||state.focusSwap))) return;
  if(state.pending==="tab"&&source==="select") return;
  clearTimeout(state.changeTimer);
  state.pending=source;
  state.changeTimer=setTimeout(async()=>{
    if(state.disposed||state.busy) return;
    state.pending=false;
    if(source==="select"&&(!state.follow||state.page!=="board"||state.focusSwap||$("finder").open||document.hidden)) return;
    if(source==="tab"&&(state.page!=="board"||state.focusSwap)) {
      // 用户正在填表时不抢走正在输入的内容，导出前还会再核实一次。
      try {
        const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
        if(state.board&&!RoboBoard.sameDoc(doc,state.board.doc)) {
          markStale();render();notice("已切换文档，请重读当前板。重读后原先的修改将重置");
        } else if(!state.board&&doc?.documentType===pcbType) {
          notice("检测到 PCB，点右上角重新读取即可查看");
        }
      } catch {notice("未能确认当前文档，请重新读取");}
      return;
    }
    await task(()=>refreshBoard(source),true);
  },source==="tab"?240:135);
}
function subscribe() {
  state.events?.dispose();
  try {
    state.events=Assist.listen(eda,()=>scheduleRead("select"),()=>scheduleRead("tab"));
  } catch {state.events=null;}
}
function back() {
  if(state.page==="wire") go("board");
  else if(state.page==="assembly") go("builder");
  else if(state.page==="builder"&&state.board) go("board");
  else if(state.focusSwap) {state.focusSwap=false;go("board");}
  else return false;
  return true;
}
$("socketFields").innerHTML=Sockets.fields(data.roles,signalNames);
for(const [id,entries] of [["motor",data.motors],["canEnd",data.can]]) {
  for(const [key,name] of Object.entries(entries)) $(id).add(new Option(name,key));
}
let dark=matchMedia("(prefers-color-scheme: dark)").matches;
try {
  const preferred=localStorage.getItem("robopower.appearance");
  if(preferred) dark=preferred==="dark";
} catch { /* 不允许本地存储时仍可切换本次外观 */ }
setTheme(dark);
$("theme").onclick=()=>{
  setTheme(document.documentElement.dataset.theme!=="dark");
  try {localStorage.setItem("robopower.appearance",document.documentElement.dataset.theme);} catch { /* 仅本次生效 */ }
};
$("boardTab").onclick=()=>{state.focusSwap=false;go("board");};
$("buildTab").onclick=$("newDesign").onclick=()=>go("builder");
$("refresh").onclick=$("readAgain").onclick=()=>task(async()=>{
  subscribe();await refreshBoard();
  if(!$("info").textContent&&state.board) notice("已更新当前 PCB",true);
});
$("follow").onclick=()=>{
  state.follow=!state.follow;
  quietChecks=0;watchErrors=0;
  if(state.follow) task(()=>refreshBoard("select"));
  else {render();notice("已暂停跟随，当前接口保持不变",true);}
};
$("quick").onclick=e=>{
  const button=e.target.closest("button");if(!button) return;
  if(button.dataset.find) openFinder();else choose(button.dataset.jump);
};
$("connector").onclick=openFinder;
$("closeFinder").onclick=()=>$("finder").close();
$("finder").onclick=e=>{
  if(e.target===$("finder")) {
    const b=e.target.getBoundingClientRect();
    if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom) $("finder").close();
  }
};
$("results").onclick=e=>{
  const item=e.target.closest("[data-index]");
  if(item) choose(state.findList[Number(item.dataset.index)].ref);
};
$("search").oninput=drawResults;
$("finder").onkeydown=e=>{
  if(e.isComposing) return;
  if(e.key==="Escape") {
    e.preventDefault();e.stopPropagation();$("finder").close();return;
  }
  const search=$("search"),list=[search,...$("results").querySelectorAll("button")];
  const idx=list.indexOf(e.target);
  if(e.key==="Enter"&&e.target===search&&state.findList.length) {
    e.preventDefault();choose(state.findList[0].ref);
  } else if(idx!==-1&&["ArrowDown","ArrowUp"].includes(e.key)) {
    e.preventDefault();list[(idx+(e.key==="ArrowDown"?1:-1)+list.length)%list.length].focus();
  }
};
$("locate").onclick=()=>task(async()=>{
  await currentBoard();await RoboBoard.locate(eda,state.board,currentPart());
  notice("已在 PCB 选中 "+state.ref,true);
});
$("quickSwap").onclick=e=>{
  const b=e.target.closest("[data-swap]");if(!b) return;
  applyMode("2");
  state.focusSwap=true;swapOne(state.ref,b.dataset.swap);
  if(!amount()) state.focusSwap=false;
  render();
};
$("swapResult").onclick=e=>{if(e.target.closest("#seeBuild")) go("builder");};
$("modes").onclick=e=>{
  const b=e.target.closest("[data-mode]");if(!b) return;
  applyMode(b.dataset.mode);notice("");render();
};
$("builder").oninput=()=>{notice("");render();};
$("socketFields").onclick=e=>{
  const b=e.target.closest("[data-ref-port]");
  if(b) swapOne(b.dataset.refPort,b.dataset.choice);
};
$("changes").onclick=e=>{if(e.target.id==="undoSockets") changeSockets(pattern($("mode").value));};
$("allXh").onclick=()=>changeSockets(bits()==="111"?"000":"111");
$("undo").onclick=undo;
$("groupCount").onclick=()=>{
  state.filter="all";$("partSearch").value="";
  go("assembly");drawAssembly();
};
$("partSearch").oninput=drawAssembly;
$("filters").onclick=e=>{
  const b=e.target.closest("[data-kind]");if(!b) return;
  state.filter=b.dataset.kind;drawAssembly();
};
$("partList").onclick=e=>{
  const b=e.target.closest("[data-part]");if(b&&!b.disabled) changeMethod(b.dataset.part);
};
$("profile").onchange=()=>{
  state.manual=[];state.smt=[];render();drawAssembly();
  notice("已按新生产方式重新分组",true);
};
$("resetHand").onclick=()=>{
  $("profile").value=data.base.profile;$("profile").onchange();
};
$("finish").onclick=()=>go("builder");
$("generate").onclick=()=>task(saveProject);
$("exportWire").onclick=()=>task(exportWiring);
$("back").onclick=back;
$("cable").onclick=()=>manualWire();
$("clearWire").onclick=()=>manualWire(state.wire.source==="manual");
$("skipMap").onclick=()=>notice("");
$("acceptMap").onclick=()=>{
  const next=state.remap;
  if(next) task(async()=>{
    await currentBoard();
    const part=RoboBoard.forCable(state.board.byRef.get(next.ref),!!state.base);
    const error=Assist.checkable(part);
    if(error) throw Error(error);
    const rows=Review.readHarness(next.text,part);
    const result=Review.inspect(part,rows);
    choose(next.ref);enterWire(part,rows,"file",next.name);drawWire(result);
  });
};
$("tryCan").onclick=()=>task(()=>demoWire(false));
$("demoSwitch").onclick=()=>task(()=>demoWire(state.wire.source==="demo"&&!$("issues").classList.contains("ok")));
$("sample").onclick=()=>task(blankTable);
$("compare").onclick=()=>task(checkWire);
$("loadCable").onclick=()=>task(pickCable);
$("wireGrid").oninput=signalInput;
$("wireGrid").onpaste=pasteSignals;
$("wireGrid").onkeydown=e=>{
  if(e.isComposing||e.key!=="Enter"||e.target.dataset.signal===undefined) return;
  e.preventDefault();
  const next=$("wireGrid").querySelectorAll("input")[Number(e.target.dataset.signal)+1];
  if(next) next.focus();else task(checkWire);
};
function canDrop() {
  return ["board","wire"].includes(state.page)&&!state.stale&&!state.busy&&!$("finder").open&&!Assist.checkable(currentPart());
}
document.addEventListener("dragover",e=>{
  if(!e.dataTransfer?.types.includes("Files")) return;
  e.preventDefault();visible("drop",canDrop());e.dataTransfer.dropEffect=canDrop()?"copy":"none";
});
document.addEventListener("dragleave",e=>{if(!e.relatedTarget) visible("drop",false);});
document.addEventListener("drop",e=>{
  e.preventDefault();visible("drop",false);
  if(!canDrop()) return;
  const files=e.dataTransfer.files;
  if(files.length!==1) {notice("请每次只拖入一个接口的线束表");return;}
  task(()=>importCable(files[0]));
});
document.addEventListener("keydown",e=>{
  if(e.isComposing||e.defaultPrevented||state.busy||$("finder").open||e.ctrlKey||e.altKey||e.metaKey) return;
  if(e.key==="/"&&state.page==="board"&&state.board&&e.target.tagName!=="INPUT") {
    e.preventDefault();openFinder();
  } else if(e.key==="Escape"&&back()) {e.preventDefault();e.stopPropagation();}
});
window.addEventListener("pagehide",()=>{
  state.disposed=true;clearTimeout(state.changeTimer);clearTimeout(watchTimer);state.events?.dispose();
});
clearDraft();
subscribe();
task(()=>refreshBoard("initial"));
