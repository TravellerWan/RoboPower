"use strict";
// 这里展示已经复验的默认板 Gerber，避免将离线换座和编辑器原生重铺混为一谈。
function showKelvin() {
  let version="D3K2",cut=0,fault=false;
  const example=evd.fault;
  const tested=example.synthetic&&[24,32].every(ppm=>example.runs.some(run=>run.ppm===ppm&&
    run.normal.before_connected&&!run.normal.after_connected&&run.simulated.before_connected&&
    run.simulated.after_connected&&run.restored.before_connected&&!run.restored.after_connected));
  const configured=state.mode==="2"&&Number.isFinite(options().loads.branch_dc_a)?options().loads.branch_dc_a*2:4.5;
  let amps=Math.min(4.5,Math.max(0,configured));
  const getRevision=()=>evd.layout[version];
  function readout() {
    $("kAmps").textContent=amps.toFixed(2)+" A";
    $("kVolts").textContent=fmt(amps*8,2)+" mV";
    $("kHeat").textContent=fmt(amps*amps*8,2)+" mW";
  }
  function paint() {
    const a=getRevision(),k=a.kelvin;
    const [u,v]=k.paths,photo=evd.pictures[version][cut];
    const y=version==="D3K2"?432:464;
    const wire=example.line_mm.map(([x,y])=>[(x-36)*32,(61-y)*32].join(",")).join(" ");
    const note=fault?"错误示例 · 去掉 R8.1 后，U2.9 仍经红线连到 Q2.2。":cut===1?"移除 R8.1 后，U2.9 与 Q2.2 分离。":cut===2?"移除 R8.2 后，U2.8 与 F1.1 分离。":"两条细线从 R8 两端单独引到 U2。";
    const shape=k.paths.flatMap((p,i)=>(i?p.points.slice().reverse():p.points).map(([x,y])=>[(x-36)*32,(61-y)*32].join(","))).join(" ");
    const leader=(x,y,u,v,text,color="#e9f8fa")=>`<path d="M${x} ${y}L${u} ${v}" stroke="${color}" stroke-width="2" fill="none"/>
      <circle cx="${x}" cy="${y}" r="5" fill="${color}" stroke="#113738" stroke-width="2"/>
      <rect x="${u-68}" y="${v-19}" width="136" height="38" fill="#0b2930" stroke="${color}" rx="8"/>
      <text x="${u}" y="${v+7}" fill="${color}" font-size="21" text-anchor="middle">${text}</text>`;
    const cutArea=cut?`<rect x="${cut===1?326:502}" y="165" width="68" height="118" fill="none" stroke="#ff7979" stroke-dasharray="8 6" stroke-width="3"/>`:"";
    const verify=version==="D3K2"&&evd.cut.every(s=>s.passed)?"已核对 24 和 32 px/mm 两档铜形":"参考板 · 32 px/mm";
    const baseline=version==="D3K2"?"回路比 D3 缩小 "+(100*(1-k.area_mm2/evd.layout.D3.kelvin.area_mm2)).toFixed(1)+"%":"旧版取样线与同网主铜靠得较近";
    const bridge=fault?`<g id="kBypass">
      <polyline points="${wire}" stroke="#ff6f68" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="${32*example.width_mm}"/>
      ${leader(312,252,174,339,"盘外并线","#ffa79d")}
      <circle cx="376" cy="328" r="12" fill="none" stroke="#ff9286" stroke-width="3"/></g>`:"";
    const atPad=i=>k.paths[i].outside_pad_gap_mm.toFixed(2);
    dialog("R8 开尔文取样",`<div id="kLab">
      <section class="kGraph"><div class="kTop"><span>${fault?"模拟旁路 · 不写入工程":"真实顶层铜形 · 默认双路"}</span><div class="segmented">
        ${["D3","D3K2"].map(n=>`<button data-k-rev="${n}" class="${n===version?"active":""}">${n==="D3"?"原版 D3":"新版 D3K2"}</button>`).join("")}</div></div>
      <div class="kPhoto"><img id="kPhoto" src="data:image/png;base64,${photo}" alt="R8 与 U2 的取样走线">
      <svg viewBox="0 0 832 672" aria-hidden="true">
      ${cut?"":`<polygon points="${shape}" fill="#f3ff9950" stroke="#effd84" stroke-width="2" stroke-dasharray="7 6"/>`}
      ${cutArea}${bridge}
      ${leader(360,224,305,110,"R8.1",cut===1?"#ffa295":"#93ffe4")}
      ${leader(536,224,606,110,"R8.2",cut===2?"#ffa295":"#ffcc99")}
      ${leader(376,y,246,y+50,"U2.9", "#93ffe4")}
      ${leader(392,y,516,y+50,"U2.8", "#ffcc99")}
      <path d="M44 623 h160 M44 615v16 M204 615v16" stroke="white" stroke-width="3"/>
      <text x="125" y="606" text-anchor="middle" fill="white" font-size="21">5 mm</text>
      </svg></div><div id="kStatus" class="${fault?"kError":""}" aria-live="polite">${icon(fault?"info":"check")}${note}</div></section>
      <section class="kDetail"><div class="kOver">${clean(version)}　/　LTC4368</div><h2>${fault?"原板数据 · 红线为人为添加":baseline}</h2>
      <div id="kMetrics"><div><b>${k.area_mm2.toFixed(2)}</b><small>回路面积 mm²</small></div><div><b>${k.parallel_mm.toFixed(2)}</b><small>末段并行 mm</small></div>
      <div><b>${a.wide_entries.length}</b><small>全板过宽入盘</small></div></div>
      <div class="kPin"><i></i><b>SENSE</b><span>R8.1 → U2.9</span><strong>${u.length_mm.toFixed(2)} mm</strong></div>
      <div class="kPin negative"><i></i><b>VOUT</b><span>R8.2 → U2.8</span><strong>${v.length_mm.toFixed(2)} mm</strong></div>
      <small>焊盘外取样线至同网主铜的最小间隙依次为 ${atPad(0)} 和 ${atPad(1)} mm。面积按引脚中心连线闭合计算。</small>
      <div class="kSep"><div class="between"><h3>虚拟去焊盘</h3>
        ${version==="D3K2"&&tested?`<button id="kFault" aria-pressed="${fault}">${fault?"移除红线再测":"试一次盘外并线"}</button>`:""}</div><div class="segmented" id="cutChoices">
        ${["原铜形","去掉 R8.1","去掉 R8.2"].map((name,i)=>`<button data-cut="${i}" class="${cut===i?"active":""}">${fault&&i===0?"恢复原铜形":name}</button>`).join("")}</div>
        <small>${fault?"两档铜图均检测到旁路。取样线提前接入主干，可能把功率铜的压降也算进去。移除红线可复测。":verify+"。去掉焊盘后仍然相连，说明可能有盘外旁路。仅改变图像副本。"}</small></div>
      <div class="kSep"><div class="between"><h3>8 mΩ 分流器 · 假设电流</h3><b id="kAmps"></b></div>
        <input type="range" min="0" max="4.5" step="0.01" id="kSlider" aria-label="假设电机母线电流" value="${amps}">
        <div class="between"><span>理想压降 <b id="kVolts"></b></span><span>电阻发热 <b id="kHeat"></b></span></div></div>
      <p>R8 是两端器件。独立走线仍受焊盘和焊接误差影响，图示不代表实测精度。换座或改版后需另行复查。</p></section>
    </div>`);
    all("[data-k-rev]").forEach(el=>el.onclick=()=>{version=el.dataset.kRev;fault=false;paint();});
    all("[data-cut]").forEach(el=>el.onclick=()=>{cut=+el.dataset.cut;fault=false;paint();});
    if($("kFault")) $("kFault").onclick=()=>{
      fault=!fault;cut=1;paint();
      $("kFault").focus({preventScroll:true});
      if(innerWidth<=820) $("kBypass")?.closest(".kGraph").scrollIntoView({block:"start"});
    };
    $("kSlider").oninput=e=>{amps=+e.target.value;readout();};
    readout();
  }
  paint();
}
