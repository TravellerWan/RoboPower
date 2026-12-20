"use strict";
// 只在模板和实板逐脚吻合时使用功能说明，不给陌生网络套电压或接线定义。
const Assist=(()=>{
  const names={
    CTRL5:"5 V 输出",GND:"参考地",RAW:"电池正极",FUSED:"保险后输入",VBUS:"主母线",
    AUX_F:"辅助电源",ADC_OUT:"母线采样",EN_IN:"使能输入",FAULT_N:"故障指示",
    PWR_1:"电机 1 电源",PWR_2:"电机 2 电源",TERM:"终端电阻",
    CAN_H:"CAN 高线",CAN_L:"CAN 低线"
  };
  function signal(net,known) {
    if(!known) return ["plain",""];
    const tone=net==="GND"?"ground":/^CAN_[HL]$/.test(net)?"bus":
      /^(CTRL5|RAW|FUSED|VBUS|AUX_F|PWR_\d+)$/.test(net)?"power":"plain";
    return [tone,names[net]||""];
  }
  const normalized=s=>String(s??"").normalize("NFKC").toLowerCase().replace(/[\s_\-]+/g,"");
  function find(parts,query,title) {
    const words=query.trim().split(/\s+/).map(normalized).filter(Boolean);
    if(!words.length) return parts;
    return parts.map(part=>{
      const ref=normalized(part.ref);
      const fields=[ref,part.mpn,part.code,title(part),...part.pins.map(p=>p.net)].map(normalized);
      let score=0;
      for(const word of words) {
        if(ref===word) score+=12;
        else if(ref.startsWith(word)) score+=8;
        else if(fields.includes(word)) score+=4;
        else if(fields.some(t=>t.includes(word))) score++;
        else return null;
      }
      return {part,score};
    }).filter(Boolean).sort((a,b)=>b.score-a.score).map(r=>r.part);
  }
  function portTitle(p,key,titles) {
    if(key&&Object.hasOwn(titles,p.ref)) return titles[p.ref];
    return p.mpn||p.code||"";
  }
  function parseSignals(text) {
    const rows=text.replace(/^\uFEFF/,"").trim().split(/\r?\n/);
    if(rows.length>1) return rows.map(t=>t.trim());
    return rows[0].split(/[\t,，;；、]/.test(rows[0])?/[\t,，;；、]/:/\s+/).map(t=>t.trim());
  }
  function fileRef(text,review) {
    const value=text.replace(/^\uFEFF/,"").trim();
    if(value.length>131072) return "";
    let rows;
    if(/^[\[{]/.test(value)) {
      let doc;
      try {doc=JSON.parse(value);} catch {throw Error("JSON 格式有误，请检查括号、引号和逗号");}
      rows=Array.isArray(doc)?doc:doc?.rows;
    } else rows=review.readCSV(value);
    if(!Array.isArray(rows)||!rows.length) return "";
    const refs=rows.map(r=>r?.ref);
    if(new Set(refs).size>1) throw Error("同一张表中含多个位号，请每次核对一个接口");
    return typeof refs[0]==="string"?refs[0]:"";
  }
  function checkable(part) {
    if(!part) return "请选择接口";
    if(part.pins.length>32) return "核线支持最多 32 脚，仍可导出接线表";
    const ids=part.pins.map(p=>p.no);
    if(new Set(ids).size!==ids.length) return "同一脚号出现多次，请在 PCB 上核对焊盘";
    return "";
  }
  function preferPorts(ports,active) {
    const score=p=>/^(J|P|CN|X|CON)\d/i.test(p.ref)?0:p.ref.startsWith("F")?2:1;
    const list=[...ports].sort((a,b)=>score(a)-score(b));
    const refs=list.slice(0,5).map(p=>p.ref);
    if(active&&!refs.includes(active)) refs[refs.length-1]=active;
    return refs;
  }
  function listen(api,select,tab) {
    // 仅订阅选中和标签切换，不订阅鼠标移动；浮窗重开时替换自己的旧监听。
    const disposers=[];
    const attach=(target,method,id,type,fn)=>{
      if(!target||typeof target[method]!=="function"||typeof target.removeEventListener!=="function") return false;
      try {
        if(target.isEventListenerAlreadyExist?.(id)) target.removeEventListener(id);
        const ret=target[method](id,type,fn,false);
        if(ret===false||target.isEventListenerAlreadyExist?.(id)===false) return false;
        disposers.push(()=>{try{target.removeEventListener(id);}catch{ /* 编辑器已先关闭 */ }});
        return true;
      } catch {return false;}
    };
    const selected=attach(api.pcb_Event,"addMouseEventListener","robopower.select","selected",select);
    const tabs=attach(api.dmt_Event,"addEditorTabEventListener","robopower.tab","toggle",tab);
    return {selected,tabs,dispose:()=>disposers.splice(0).forEach(stop=>stop())};
  }
  return {signal,find,portTitle,parseSignals,fileRef,checkable,preferPorts,listen};
})();
if(typeof module!=="undefined"&&module.exports) module.exports=Assist;
