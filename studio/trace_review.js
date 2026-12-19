"use strict";
// 顶层直线追踪不依赖固定网名或位号。独立于原生 DRC 和默认样例的 Gerber 复验。
const TraceReview=(()=>{
  const key=(x,y)=>x+","+y;
  const equal=(a,b)=>a[0]===b[0]&&a[1]===b[1];
  const dist=(p,a,b)=>{
    const dx=b[0]-a[0],dy=b[1]-a[1];
    const t=Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy||1)));
    return Math.hypot(p[0]-a[0]-dx*t,p[1]-a[1]-dy*t);
  };
  function touches(a,b,c,d) {
    const cross=(p,q,r)=>(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);
    return cross(a,b,c)*cross(a,b,d)<0&&cross(c,d,a)*cross(c,d,b)<0;
  }
  function holeTouches(p,x,y,d) {
    const dx=Math.abs(x-p.x),dy=Math.abs(y-p.y),w=p.w/2,h=p.h/2;
    if(dx>w+d/2||dy>h+d/2) return false;
    if(p.shape==="ELLIPSE"&&w!==h) return true;
    const r=p.shape==="RECT"?0:Math.min(w,h);
    return Math.hypot(Math.max(0,dx-w+r),Math.max(0,dy-h+r))<=r+d/2;
  }
  function overview(board) {
    const axes=[],holes=[],map=new Map();
    for(const p of board.parts) for(const t of p.pins) {
      const k=key(t.x,t.y);
      if(!map.has(k)) map.set(k,[]);
      map.get(k).push({p,t});
    }
    for(const [side,net,x,y,u,v,width] of board.layout.tracks) {
      if(x!==u&&y!==v) continue;
      for(const [a,b] of [[x,y],[u,v]]) for(const {p,t} of map.get(key(a,b))||[]) {
        if(t.net!==net||t.layer!==12&&t.layer!==side) continue;
        const span=x===u?t.w:t.h;
        if(width>span+.001) axes.push({ref:p.ref,pin:t.no,net,width,span});
      }
    }
    const pads=[...map.values()].flat().sort((a,b)=>a.t.x-b.t.x);
    const viaList=board.layout.vias.slice().sort((a,b)=>a[0]-b[0]);
    const maxRadius=Math.max(0,...pads.map(({t})=>t.w/2));
    let start=0;
    const biggest=Math.max(0,...viaList.map(v=>v[3]/2));
    for(const [x,y,,d] of viaList) {
      while(start<pads.length&&pads[start].t.x<x-maxRadius-biggest) start++;
      for(let i=start;i<pads.length&&pads[i].t.x<=x+maxRadius+d/2;i++) {
        const {p,t}=pads[i];
        if(holeTouches(t,x,y,d)) holes.push({ref:p.ref,pin:t.no,x,y});
      }
    }
    return {axes,holes};
  }
  function inputs(board,p) {
    if(!p||p.pins.length!==2||p.pins.some(t=>!t.net)||p.pins[0].net===p.pins[1].net) return [];
    return board.parts.filter(u=>u!==p&&u.pins.length>=3&&p.pins.every(t=>u.pins.filter(q=>q.net===t.net).length===1));
  }
  function path(board,start,dest) {
    const net=start.net;
    const segs=board.layout.tracks.filter(t=>t[0]===1&&t[1]===net).map(t=>({a:t.slice(2,4),b:t.slice(4,6),width:t[6]}));
    const nodes=new Map(),push=(pt,t)=>{
      const k=key(...pt);
      if(!nodes.has(k)) nodes.set(k,[]);
      nodes.get(k).push(t);
    };
    for(const t of segs) if(t.width<=.3001) {push(t.a,t);push(t.b,t);}
    const startPt=[start.x,start.y],target=[dest.x,dest.y],points=[startPt],used=new Set();
    if(!segs.some(s=>s.width>.3&&(equal(s.a,startPt)||equal(s.b,startPt)))) throw Error(net+" 没有独立宽线直达电阻焊盘中心");
    let length=0;
    while(!equal(points.at(-1),target)) {
      const p=points.at(-1);
      const list=(nodes.get(key(...p))||[]).filter(t=>!used.has(t));
      if(list.length!==1||used.size>160) throw Error(net+" 细线中断、分叉或走法超出支持范围");
      const t=list[0],q=equal(t.a,p)?t.b:t.a;
      used.add(t);points.push(q);length+=Math.hypot(q[0]-p[0],q[1]-p[1]);
    }
    if(!used.size||(nodes.get(key(...target))||[]).length!==1) throw Error(net+" 检测引脚存在额外连接");
    for(const original of used) {
      let s=original;
      // 只在分流焊盘外检测功率铜搭接。宽线圆端进入同一焊盘属于正常连接。
      if(equal(s.a,startPt)||equal(s.b,startPt)) {
        const q=equal(s.a,startPt)?s.b:s.a;
        const dx=q[0]-start.x,dy=q[1]-start.y;
        const ratio=start.shape==="RECT"?Math.min(dx?start.w/(2*Math.abs(dx)):Infinity,dy?start.h/(2*Math.abs(dy)):Infinity):
          Math.min(start.w,start.h)/(2*Math.hypot(dx,dy));
        if(ratio>=1) throw Error(net+" 第一段止于焊盘内部，需人工确认引出点");
        s={...original,a:[start.x+ratio*dx,start.y+ratio*dy],b:q};
      }
      for(const [x,y,,d,name] of board.layout.vias) if(net===name&&dist([x,y],original.a,original.b)<=(d+s.width)/2)
        throw Error(net+" 细线接到同网过孔");
      for(const t of segs) {
        if(used.has(t)) continue;
        if(touches(s.a,s.b,t.a,t.b)) throw Error(net+" 细线穿过同网铜段");
        if(Math.min(dist(t.a,s.a,s.b),dist(t.b,s.a,s.b),dist(s.a,t.a,t.b),dist(s.b,t.a,t.b))<=(s.width+t.width)/2)
          throw Error(net+" 取样线离开焊盘后与同网支路相交");

      }
    }
    return {start:start.no,end:dest.no,net,points,length:+length.toFixed(4)};
  }
  function pair(board,shunt,ic) {
    if(!ic||!shunt) return {paths:[],reason:"请选择由两条不同网络连接的电阻和检测器件。"};
    try {
      if(!inputs(board,shunt).includes(ic)) throw Error("两端网络不完整或检测器件同网脚不唯一");
      const paths=shunt.pins.map(t=>path(board,t,ic.pins.find(u=>u.net===t.net)));
      const seq=paths[0].points.concat(paths[1].points.slice().reverse());
      const area=Math.abs(seq.reduce((a,[x,y],i)=>{
        const [u,v]=seq[(i+1)%seq.length];return a+x*v-y*u;
      },0)/2);
      return {paths,area:+area.toFixed(5),reason:""};
    } catch(e) {return {paths:[],reason:e.message};}
  }
  return {overview,pair,inputs};
})();
if(typeof module!=="undefined"&&module.exports) module.exports=TraceReview;

function traceScreen(board) {
  const notes=TraceReview.overview(board);
  const shunts=board.parts.filter(p=>p.pins.length===2&&p.pins[0].net&&p.pins[1].net&&p.pins[0].net!==p.pins[1].net);
  const shunt=shunts.find(p=>p.ref===rv.shunt)||(!rv.source?shunts.find(p=>p.ref==="R8"):null);
  const monitors=TraceReview.inputs(board,shunt);
  const monitor=monitors.find(p=>p.ref===rv.monitor)||(!rv.source?monitors.find(p=>p.ref==="U2"):null)||(monitors.length===1?monitors[0]:null);
  const result=TraceReview.pair(board,shunt,monitor);
  return {...notes,...result,shunt:shunt?.ref||"",monitor:monitor?.ref||"",hardware_verified:false,scope:"顶层直线初筛，未检查铺铜或完整铜区"};
}
function renderTraces() {
  const b=rv.board;
  if(!b.layout) {
    $("rvBody").innerHTML=rvAny("四路只有原理图。请回到双路，或直接打开本地 .epcb2 文件。","没有可检查的板图");return;
  }
  const result=traceScreen(b);
  const shunts=b.parts.filter(p=>p.pins.length===2&&p.pins[0].net&&p.pins[1].net&&p.pins[0].net!==p.pins[1].net);
  const monitors=TraceReview.inputs(b,rvPart(result.shunt));
  const select=(items,current,empty)=>rvOption("",empty,current)+items.map(x=>rvOption(x.ref,x.ref+" · "+(x.item||x.pkg),current)).join("");
  const issues=[...result.axes.map(x=>({...x,desc:"接入线 "+x.width+" mm，焊盘 "+x.span+" mm"})),
    ...result.holes.map(x=>({...x,desc:"过孔环可能压焊盘 · "+x.x+", "+x.y}))];
  const located=rv.traceRef&&rvPart(rv.traceRef);
  const current=located?.ref||result.shunt;
  const intro=result.reason?clean(result.reason):`<strong>两条顶层细线直达取样焊盘</strong><b>回路面积 ${fmt(result.area,2)} mm²</b>`;
  const report=result.paths.map(t=>`<p>${clean(result.shunt)}.${clean(t.start)} → ${clean(result.monitor)}.${clean(t.end)}　${clean(t.net)}　<b>${fmt(t.length,2)} mm</b></p>`).join("");
  const built=rv.source?null:state.view.layout_check;
  const extra=built?`<div class="rvBlock"><h3>当前模板的其他检查</h3><p>悬空线端 ${built.open_ends.length}　阻容中间穿线 ${built.passive_crossings.length}<br>CAN 过孔 ${built.can_vias}　地过孔 ${built.ground_vias}<br>最小丝印字高 ${built.min_legend_mm} mm</p>${rvBtn("rvKelvin","看默认板实铜试验")}</div>`:"";
  $("rvBody").innerHTML=`<div class="rvTrace"><div class="rvTools"><div class="rvTraceSelect">
    <label>采样电阻<select id="rvShunt">${select(shunts,result.shunt,"选择两脚器件")}</select></label>
    <label>检测芯片<select id="rvMonitor">${select(monitors,result.monitor,"请选择同网芯片")}</select></label>
    </div>${current?rvBtn("rvTraceZoom",rv.zoom?"看整板":"放大定位"):""}</div>
    ${reviewMap(b,{ref:current,focus:located?[]:[result.monitor],paths:located?[]:result.paths})}
    <div class="rvTraceResult ${result.reason?"warn":""}"><div class="rvTools">${intro}${located?rvBtn("rvTraceBack","返回取样线","link"):""}</div>${report}</div></div>
    <div class="rvRail"><h2>布线初筛</h2><p>轴向入盘过宽　<b>${result.axes.length}</b> 处<br>过孔环可能压盘　<b>${result.holes.length}</b> 处</p>
    ${issues.slice(0,120).map(x=>`<button class="rvLink ${x.ref===current?"chosen":""}" data-at-pad="${clean(x.ref)}"><b>${clean(x.ref)}.${clean(x.pin)}</b>　${clean(x.desc)}</button>`).join("")}
    ${issues.length>120?"<small>只显示前 120 项，详见导出的复核包。</small>":""}${extra}
    <div class="rvBlock"><h3>读图范围</h3><p>仅追踪端点相接且宽度不超过 0.30 mm 的顶层细线。用同网的两脚器件和检测芯片指定目标。手工确认器件确为分流器和相应检测输入。</p><p>初筛跳过铜区、弧线和复杂封装。换层、不同线宽、铜面连接或多脚同网需回编辑器确认。</p></div></div>`;
  $("rvShunt").onchange=e=>{rv.shunt=e.target.value;rv.monitor="";rv.traceRef="";rv.zoom=true;renderReview();};
  $("rvMonitor").onchange=e=>{rv.monitor=e.target.value;rv.traceRef="";rv.zoom=true;renderReview();};
  const focus=ref=>{rv.traceRef=ref;rv.zoom=true;renderReview();};
  all("[data-at-pad]").forEach(x=>x.onclick=()=>focus(x.dataset.atPad));
  rvOn("rvKelvin",showKelvin);
  rvOn("rvTraceZoom",()=>{rv.zoom=!rv.zoom;renderReview();});
  rvOn("rvTraceBack",()=>focus(""));
  mapClick(ref=>{if(shunts.some(p=>p.ref===ref)){rv.shunt=ref;rv.monitor="";focus("");}else focus(ref);});
}
