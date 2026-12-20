/* 标签与引线只存在于工作台。标签定位使用当前封装的图元坐标。 */
function paintGuide() {
  const guide=$("portGuide"), el=$("diagram");
  const visible=state.layer==="ports" && state.mode==="2" && state.zoom===1 && camera;
  guide.hidden=!visible;
  if(!visible) return;
  const w=el.clientWidth,h=el.clientHeight;
  const compact=w<930||camera.scale<5.9, narrow=w<500||camera.scale<3.65;
  guide.classList.toggle("compact",compact);
  guide.classList.toggle("narrow",narrow);
  const radius=narrow?36:compact?51:72;
  const top=compact?15:21,bottom=h-top;
  let labels="",lines="";
  const mapping=[
    ["J1","电池输入","XT60","left"],["J2","CAN 输入","","top"],["J3","电机 1","2+2","top"],
    ["J4","电机 2","2+2","top"],["J9","制动吸收","","right"],["J8","5 V 输出","","base"],
    ["J10","使能 / 故障","","base"],["J7","电压采样","","base"]];
  for(const [ref,title,hint,side] of mapping) {
    const item=el.querySelector('.part[data-ref="'+ref+'"]');
    if(!item) continue;
    const b=item.getBBox();
    const x=(b.x+b.width/2-camera.x)*camera.scale,y=(b.y+b.height/2-camera.y)*camera.scale;
    const x0=side==="left"?radius+5:side==="right"?w-radius-5:x;
    let tx=Math.max(radius,Math.min(w-radius,x0));
    const ty=side==="top"?top:side==="base"?bottom:y;
    const ey=side==="top"?y-b.height*camera.scale/2-2:side==="base"?y+b.height*camera.scale/2+2:y;
    const ex=side==="left"?x-b.width*camera.scale/2-2:side==="right"?x+b.width*camera.scale/2+2:x;
    if(narrow&&side==="top") tx=ref==="J2"?w*.25:ref==="J3"?w*.56:w*.84;
    lines+=`<path d="M${tx} ${ty} L${ex} ${ey}" stroke="#419983" stroke-width="1.4" fill="none"/><circle cx="${ex}" cy="${ey}" r="3.3" fill="#b2fa8d" stroke="#176552"/>`;
    labels+=`<button class="${state.view?.compact.includes(ref)?"swapped":""}" style="left:${tx}px;top:${ty}px" data-mark="${ref}"><b>${ref}</b>${title}${hint&&!compact?"<em>"+hint+"</em>":""}</button>`;
  }
  guide.innerHTML='<svg aria-hidden="true">'+lines+'</svg>'+labels;
}
function comparisonTable() {
  const old=data.comparison.D3, newer=data.comparison.D3K2;
  const a=old.cases[0],b=newer.cases[0];
  const values=[
    ["取样回路面积",evd.layout.D3.kelvin.area_mm2,evd.layout.D3K2.kelvin.area_mm2,"mm²"],
    ["U2 至 Q2 栅极",old.paths_mm["U2-10/Q2-1"],newer.paths_mm["U2-10/Q2-1"],"mm"],
    ["电机 1 铜压降",a.motor_1_mv,b.motor_1_mv,"mV"],
    ["电机 2 铜压降",a.motor_2_mv,b.motor_2_mv,"mV"],
    ["5 V 铜压降",a.control_5v_mv,b.control_5v_mv,"mV"],
    ["总铜损",a.copper_mw,b.copper_mw,"mW"],
    ["CAN 最大线长差",Math.max(...Object.values(old.can_delta_mm)),Math.max(...Object.values(newer.can_delta_mm)),"mm"],
    ["保护芯片 VIN 路径",old.paths_mm["U2-1/Q1-2"],newer.paths_mm["U2-1/Q1-2"],"mm"]
  ];
  return `<div class="compare"><h3>默认双路样例 · 改板前后对比</h3>
    <small>固定试算工况，电机共 4.5 A，控制板 5 V / 0.60 A，辅助输入 0.5 A，70 µm 铜，20 °C。</small>
    ${rowTable(["比较项","D3","D3K2","变化"],values.map(([name,from,to,unit])=>[name,
      fmt(from,2)+" "+unit,fmt(to,2)+" "+unit,
      `<b class="${to>from?"negative":"positive"}">${to>from?"+":""}${fmt((to/from-1)*100,1)}%</b>`]))}
    <small>长度与面积来自布线坐标。铜阻由同档 Gerber 与 IPC 估算，未计元件、线束、保险及温升。D3K2 采用钝角分流，保留开尔文引线，总铜损略升。这里始终展示默认样例。</small></div>`;
}
let tour=-1,savedView=null;
function endGuide() {
  if(tour<0) return;
  tour=-1;
  hide("steps",true);
  $("canvas").classList.remove("inTour");
  resetView();
  if(savedView&&state.mode==="2") {
    state.net=savedView.net;state.layer=savedView.layer;
    $("planes").checked=savedView.planes;$("tears").checked=savedView.tears;
  }
  savedView=null;
  drawView();
}
function stepGuide(i) {
  const instructions=[
    "点接口名称看脚序。电池在左，电机在上。",
    "主电源经过保险和保护，再分给两路电机。",
    "底层有地铜和单独的宽回流线。",
    "青色是 CAN。两个信号都走顶层。",
    "黄色是焊盘入口的泪滴，可逐个放大。",
    "在左侧点 XH 即可换 J8，再生成新工程。"
  ];
  if(i>=instructions.length) return endGuide();
  tour=Math.max(i,0);
  $("canvas").classList.add("inTour");
  hide("steps",false);
  resetView();drawView();
  if(i===0) setLayer("ports");
  if(i===1) {setLayer("top");setNet("power");}
  if(i===2) setNet("ground");
  if(i===3) {setLayer("top"); setNet("can");}
  if(i===4) inspectDrop();
  if(i===5) partDetails("J8");
  $("steps").innerHTML=`<b>${i+1} / 6</b><span>${instructions[i]}</span>${i?'<button id="tourBack" class="square" aria-label="上一步">'+icon("left")+'</button>':""}
    <button class="nextStep" id="tourNext">${i===5?"完成":"下一步"}</button><button class="square" id="tourOff" aria-label="退出演示">${icon("close")}</button>`;
  if($("tourBack")) $("tourBack").onclick=()=>stepGuide(i-1);
  $("tourNext").onclick=()=>stepGuide(i+1);
  $("tourOff").onclick=endGuide;
}
function bindGuides() {
  $("portGuide").onclick=e=>{
    const badge=e.target.closest("[data-mark]");
    if(badge) partDetails(badge.dataset.mark);
  };
  $("how").onclick=()=>{
    if(state.page==="review") {reviewHelp();return;}
    if(state.mode!=="2"||!fresh()) { $("help").click();return; }
    if(tour>=0) return endGuide();
    activatePage("design");
    savedView={layer:state.layer,net:state.net,planes:$("planes").checked,tears:$("tears").checked};
    stepGuide(0);
  };
  document.addEventListener("click",e=>{
    if(tour>=0&&!e.target.closest("#steps,#how,#help,#modal")) {
      tour=-1; hide("steps",true); $("canvas").classList.remove("inTour");
      savedView=null;
    }
  },true);
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&tour>=0&&!$("modal").open) endGuide();},true);
}
