"use strict";
// 比较板端定义。是否能配插、额定电流与机械方向仍由使用者核实。
const Sockets=(()=>{
  function diff(before,after,roles) {
    const changed=[];
    for(const ref of roles) {
      const was=before.rows.find(r=>r.ref===ref),now=after.rows.find(r=>r.ref===ref);
      const old=before.pins[ref]||[],pins=after.pins[ref]||[];
      const pinState=!pins.length||!old.length||[...old,...pins].some(s=>!s||s==="NC")?"待核":
        old.length===pins.length&&old.every((n,i)=>n===pins[i])?"不变":"有变";
      const from=before.compact.includes(ref),to=after.compact.includes(ref);
      if(from===to&&pinState==="不变"&&was&&now&&["package","supplier_part","manufacturer_part"].every(k=>was[k]===now[k])) continue;
      const prev=was?.supplier_part||"",next=now?.supplier_part||"";
      const sourcing=[];
      if(prev&&prev!==next) sourcing.push("撤下 "+prev);
      if(prev&&prev===next&&from!==to) sourcing.push("仍用 "+prev+"，料号待核");
      else if(next) sourcing.push("候选 "+next);
      else sourcing.push("新料号待核");
      if(next&&!now?.manufacturer_part) sourcing.push("型号待核");
      changed.push({ref,from,to,old,pins,pinState,sourcing:sourcing.join(" · ")});
    }
    return changed;
  }
  function fields(roles,names) {
    return roles.map(ref=>`<div class="socketRow">
      <span><b>${ref}</b> ${clean(names[ref])}</span>
      <input type="hidden" data-port="${ref}" id="port${ref}" value="0">
      <div class="socketChoice" role="group" aria-label="${ref} ${clean(names[ref])} 插座">
        <button data-ref-port="${ref}" data-choice="0" aria-label="${ref} 端子 5.08 mm">端子 5.08</button>
        <button data-ref-port="${ref}" data-choice="1" aria-label="${ref} XH 2.50 mm">XH 2.50</button>
      </div></div>`).join("");
  }
  function paint(root) {
    for(const button of root.querySelectorAll("[data-ref-port]")) {
      const id="port"+button.dataset.refPort;
      button.setAttribute("aria-pressed",String(root.querySelector("#"+id).value===button.dataset.choice));
    }
  }
  function summary(list) {
    if(!list.length) return "";
    const pitch=b=>b?"XH 2.50":"端子 5.08";
    const pins=arr=>arr.map((n,i)=>`<span><b>${i+1}</b> ${clean(n||"未知")}</span>`).join("");
    const rows=list.map(c=>`<div class="changeRow" data-changed="${c.ref}">
      <strong>${c.ref}　${pitch(c.from)} → ${pitch(c.to)} mm</strong>
      <div class="pinCheck ${c.pinState==="不变"?"":"caution"}"><em>脚序${c.pinState}</em>
        ${c.pinState==="有变"?pins(c.old)+" → ":""}${pins(c.pins)}</div>
      <span class="sourceNote">${clean(c.sourcing)}</span></div>`).join("");
    return rows+`<div class="changeEnd"><span>核对配对插头、尺寸和方向</span><button class="link" id="undoSockets">恢复插座</button></div>`;
  }
  return {diff,fields,paint,summary};
})();
if(typeof module!=="undefined"&&module.exports) module.exports=Sockets;
