"use strict";
// 只读嘉立创当前 PCB。所有定位与导出动作重新比对文档及其插座，切换工程后不沿用旧选择。
const RoboBoard=(()=>{
  const sameDoc=(a,b)=>a&&b&&a.uuid===b.uuid&&a.tabId===b.tabId&&a.parentProjectUuid===b.parentProjectUuid&&a.documentType===b.documentType;
  const connector=ref=>/^(?:J|P|CN|X|JP|CON|F)\d/i.test(ref);
  function snapshot(components,selected,review) {
    const parts=[],chosen=new Set(selected);
    let unnumbered=0;
    for(const c of components) {
      const ref=c.getState_Designator(),id=c.getState_PrimitiveId();
      const pads=c.getState_Pads();
      if(!ref||!id||!Array.isArray(pads)) continue;
      const pins=[];
      for(const pad of pads) {
        const no=String(pad.padNumber??"").trim(),net=String(pad.net??"").trim();
        if(!no) {unnumbered++;continue;}
        pins.push({no,net});
      }
      if(!pins.length) continue;
      pins.sort((p,q)=>review.sorted(p.no,q.no));
      const part={ref,id,pins,code:c.getState_SupplierId()||"",mpn:c.getState_ManufacturerId()||"",
        footprint:c.getState_Footprint()?.uuid||""};
      parts.push(part);
    }
    const byRef=review.unique(parts,p=>p.ref,"位号");
    const ports=parts.filter(p=>connector(p.ref)||chosen.has(p.id)).sort((a,b)=>review.sorted(a.ref,b.ref));
    const selectedPart=ports.find(p=>chosen.has(p.id));
    return {parts,ports,byRef,selected:selectedPart?.ref,unnumbered,complete:components.length===parts.length};
  }
  function matches(board,view,roles) {
    // 即使位号相同也不据此套模板。所有编号脚、网络、三个接口封装均须对应。
    if(!board.complete||!view.footprints||board.parts.length!==Object.keys(view.pins).length) return false;
    return roles.every(ref=>view.footprints[ref]&&board.byRef.get(ref)?.footprint===view.footprints[ref])&&
      board.parts.every(p=>{
        const expected=view.pins[p.ref];
        return Array.isArray(expected)&&expected.length===p.pins.length&&
          p.pins.every((pin,i)=>pin.no===String(i+1)&&pin.net&&pin.net===expected[i]);
      });
  }
  function identify(board,data) {
    const entries=Object.entries(data.cases).filter(([key,v])=>key.startsWith("2")&&matches(board,v,data.roles));
    return entries.length===1?entries[0][0]:"";
  }
  async function read(api,pcbType,review) {
    const current=()=>api.dmt_SelectControl.getCurrentDocumentInfo();
    const doc=await current();
    if(!doc||doc.documentType!==pcbType) return null;
    if(!doc.tabId||!doc.uuid) throw Error("当前 PCB 尚未就绪，请点读取当前板");
    const list=await api.pcb_PrimitiveComponent.getAll();
    if(!Array.isArray(list)) throw Error("无法读取当前板，请检查扩展的工程读取权限");
    const selection=await api.pcb_SelectControl.getAllSelectedPrimitives_PrimitiveId();
    if(!sameDoc(doc,await current())) throw Error("已切换文档，请重新读取当前板");
    return {...snapshot(list,selection||[],review),doc};
  }
  function sameBoard(a,b) {
    return !!sameDoc(a?.doc,b?.doc)&&a.complete===b.complete&&a.parts.length===b.parts.length&&
      a.parts.every(p=>JSON.stringify(p)===JSON.stringify(b.byRef.get(p.ref)));
  }
  async function requireCurrent(api,board,pcbType,review) {
    const live=await read(api,pcbType,review);
    if(!sameBoard(live,board)) {
      throw Error("当前板或引脚已变化，请先点“读取当前板”");
    }
    return live;
  }
  async function locate(api,board,part) {
    if(!sameDoc(board.doc,await api.dmt_SelectControl.getCurrentDocumentInfo())) throw Error("请重新读取当前板");
    if(!await api.pcb_SelectControl.doSelectPrimitives([part.id])) throw Error("嘉立创未选中 "+part.ref);
    if(!sameDoc(board.doc,await api.dmt_SelectControl.getCurrentDocumentInfo())) throw Error("已切换文档");
    if(!await api.dmt_EditorControl.zoomToSelectedPrimitives(board.doc.tabId)) throw Error("已选中 "+part.ref+"，缩放未完成");
  }
  function wiring(board) {
    const neutral=x=>/^[=+@\-＝＋＠－]/.test(String(x).trimStart())?"'"+x:x;
    return [["位号","脚号","板端网络","板上型号","板上料号"],...board.ports.flatMap(p=>
      p.pins.map(pin=>[p.ref,pin.no,pin.net,p.mpn,p.code].map(neutral)))];
  }
  function forCable(part,matched) {
    // 仅在本工具模板匹配时，把内部网名解释为手工线束表里的角色。
    if(!matched) return part;
    return {...part,motor:/^J[34]$/.test(part.ref),pins:part.pins.map(p=>({...p,role:/^J[34]$/.test(part.ref)&&/^PWR_[12]$/.test(p.net)?"VCC":
      p.net==="CTRL5"?"5V":p.net==="RAW"?"VBAT+":p.net}))};
  }
  return {read,identify,requireCurrent,locate,wiring,forCable,snapshot,sameDoc,sameBoard};
})();
if(typeof module!=="undefined"&&module.exports) module.exports=RoboBoard;
