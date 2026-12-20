"use strict";
// 浏览器与命令行共用。只比较文件中明确给出的事实，未知字段不能视为匹配。
const Review = (() => {
  const sorted = (a,b)=>String(a).localeCompare(String(b),"en",{numeric:true});
  const textOf = (v,max=96)=>{
    if(typeof v!=="string"||v.length>max||/[\u0000-\u001f\u007f]/.test(v)) throw Error("名称包含控制字符、超长或类型错误");
    return v.trim();
  };
  function check(ok,message) {
    if(!ok) throw Error(message);
  }
  function unique(list,key,what) {
    const found=new Map();
    for(const v of list) {
      const name=key(v);
      check(name&&!found.has(name),what+"为空或重复 "+name);
      found.set(name,v);
    }
    return found;
  }
  // 支持 UTF-8 BOM、引号、逗号和双引号转义。字段不允许换行。
  function readCSV(raw) {
    const records=raw.replace(/^\uFEFF/,"").split(/\r?\n/).filter(line=>line.trim());
    check(records.length>1&&records.length<=8193,"CSV 缺少表头、数据或超过 8192 行");
    const rows=records.map((line,n)=>{
      let cell="",cells=[],quoted=false,ended=false;
      for(let i=0;i<=line.length;i++) {
        const c=line[i]??",";
        if(quoted) {
          if(c!=='"') cell+=c;
          else if(line[i+1]==='"') {cell+=c;i++;}
          else {quoted=false;ended=true;}
        } else if(c===",") {
          cells.push(textOf(cell,256));cell="";ended=false;
        } else if(c==='"'&&!ended&&!cell) quoted=true;
        else if(c==='"'||ended) throw Error("CSV 第 "+(n+1)+" 行引号不正确");
        else cell+=c;
      }
      check(!quoted&&cells.length<=64,"CSV 第 "+(n+1)+" 行引号未闭合或列数过多");
      return cells;
    });
    const header=rows.shift();
    unique(header,x=>x,"表头");
    return rows.map((cells,i)=>{
      check(cells.length===header.length,"CSV 第 "+(i+2)+" 行字段数与表头不符");
      return Object.fromEntries(header.map((k,j)=>[k,cells[j]]));
    });
  }
  const columns=["ref","device_pin","device_signal","board_pin"];
  function readHarness(raw,part) {
    check(raw.length<=131072,"线束文件过大");
    const src=raw.replace(/^\uFEFF/,"").trim();
    let rows;
    if(src.startsWith("{")||src.startsWith("[")) {
      const doc=JSON.parse(src);
      if(doc?.MOTOR_4P&&part.motor) {
        check(Array.isArray(doc.MOTOR_4P),"MOTOR_4P 应为数组");
        rows=template(part,doc.MOTOR_4P);
      } else rows=Array.isArray(doc)?doc:doc?.rows;
    } else rows=readCSV(src);
    check(Array.isArray(rows)&&rows.length===part.pins.length,"当前接口有 "+part.pins.length+" 脚，请逐行列出所有设备端子，空脚保留空值");
    rows=rows.map(row=>{
      check(row&&columns.every(k=>Object.hasOwn(row,k))&&Object.keys(row).length===4,"需要列 "+columns.join(", "));
      check(row.ref===part.ref,"接口与当前位号 "+part.ref+" 不符");
      const pin=n=>Number.isInteger(n)?String(n):textOf(n,32);
      return {ref:part.ref,device_pin:pin(row.device_pin),device_signal:textOf(row.device_signal,64),board_pin:pin(row.board_pin)};
    });
    unique(rows,r=>r.device_pin,"设备脚号");
    return rows;
  }
  function template(part,signals=[]) {
    return signals.map((signal,i)=>({ref:part.ref,device_pin:String(i+1),device_signal:signal,board_pin:part.pins[i]?.no||""}));
  }
  const canonical=net=>String(net||"").trim().replace(/^CAN[-_ ]?([HL])$/i,(_,k)=>"CAN_"+k.toUpperCase());
  const role=pin=>canonical(pin?.role||pin?.net);
  const ground=net=>/^(?:GND|0V|VBAT-|BAT-|VSS|-)$/.test(net);
  const positive=net=>/^(?:VCC|VDD|VBAT\+?|BAT\+|V\+|VBUS|VIN|RAW|PWR_\d+|\+?\d+(?:\.\d+)?V|\+)$/.test(net);
  function inspect(part,rows) {
    const board=unique(part.pins,p=>p.no,"板端脚号");
    unique(rows,r=>r.device_pin,"设备脚号");
    const used=new Map();
    rows.forEach(r=>used.set(r.board_pin,(used.get(r.board_pin)||0)+1));
    const missing=[...board.keys()].filter(k=>!used.has(k));
    const results=rows.map(row=>{
      const pin=board.get(row.board_pin),expected=role(pin),found=canonical(row.device_signal);
      let issue="";
      if(!pin) issue=row.board_pin?"板端无此脚":"未接线";
      else if(used.get(row.board_pin)>1) issue="重复接入";
      else if(!expected||!found||[expected,found].some(x=>/^(?:NC|N\/C|未定义|\?|UNKNOWN)$/i.test(x))) issue="定义缺失";
      else if(expected!==found) {
        if(ground(expected)&&positive(found)||ground(found)&&positive(expected)) issue="电源极性冲突";
        else if([expected,found].sort().join(",")==="CAN_H,CAN_L") issue="CAN H/L 反接";
        else if(positive(expected)||positive(found)||ground(expected)||ground(found)) issue="供电定义冲突";
        else issue="信号不符";
      }
      return {...row,net:pin?.net||"",expected,issue};
    });
    return {rows:results,missing,conflicts:results.filter(x=>x.issue).length,hardware_verified:false};
  }
  function delta(before,after) {
    const a=unique(before.parts,p=>p.ref,"位号"), b=unique(after.parts,p=>p.ref,"位号");
    const changed=[],added=[],removed=[];
    let commonPins=0,rewired=0,addedPins=0,removedPins=0;
    const physical=!!(before.layout&&after.layout);
    const same=(x,y)=>x===y||(Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<.0005);
    for(const ref of [...new Set([...a.keys(),...b.keys()])].sort(sorted)) {
      const old=a.get(ref),now=b.get(ref);
      if(!old) {added.push(ref);addedPins+=now.pins.length;continue;}
      if(!now) {removed.push(ref);removedPins+=old.pins.length;continue;}
      const details=[];
      const diff=(name,x,y,unit="")=>{
        if(!same(x,y)) details.push({name,from:x??"",to:y??"",unit});
      };
      for(const [key,name] of [["item","标值"],["pkg","封装"],["mpn","型号"],["code","料号"],["method","工艺"],["end","设备端"]]) {
        diff(name,old[key],now[key]);
      }
      if(physical) {
        diff("中心 X",old.x,now.x,"mm");diff("中心 Y",old.y,now.y,"mm");
        diff("旋转",old.angle,now.angle,"°");
      }
      const left=unique(old.pins,p=>p.no,"脚号"),right=unique(now.pins,p=>p.no,"脚号");
      for(const n of [...new Set([...left.keys(),...right.keys()])].sort(sorted)) {
        const p=left.get(n),q=right.get(n),key=ref+"."+n;
        if(!p) {addedPins++;details.push({name:key+" 新增",from:"",to:q.net});continue;}
        if(!q) {removedPins++;details.push({name:key+" 移除",from:p.net,to:""});continue;}
        diff(key+" 网络",p.net,q.net);
        if(p.net===q.net) commonPins++; else rewired++;
        if(physical) {
          for(const [k,label] of [["x","X"],["y","Y"],["drill","孔径"],["w","焊盘宽"],["h","焊盘高"],["shape","焊盘形状"],["layer","焊盘层"]]) {
            diff(key+" "+label,p[k],q[k],["shape","layer"].includes(k)?"":"mm");
          }
        }
      }
      if(details.length) changed.push({ref,details});
    }
    const config=[];
    for(const key of new Set([...Object.keys(before.options||{}),...Object.keys(after.options||{})])) {
      const x=before.options?.[key],y=after.options?.[key];
      if(x!==y) config.push({name:key,from:x??"",to:y??""});
    }
    // 方向互换仍是一段线，重复的铜段按出现次数比较。
    function changes(left,right) {
      const counts=new Map();
      for(const [set,sign] of [[left||[],1],[right||[],-1]]) for(const data of set) {
        const key=JSON.stringify(data);
        counts.set(key,(counts.get(key)||0)+sign);
      }
      let plus=0,minus=0;
      for(const n of counts.values()) if(n>0) minus+=n; else plus-=n;
      return {plus,minus};
    }
    if(physical&&JSON.stringify(before.layout.outline)!==JSON.stringify(after.layout.outline)) {
      config.push({name:"矩形板框 [X, Y, 宽, 高] mm",from:(before.layout.outline||[]).join(", "),to:(after.layout.outline||[]).join(", ")});
    }
    const geometry=physical?Object.fromEntries(["tracks","holes","vias"].map(key=>[key,changes(before.layout[key],after.layout[key])])):null;
    const groups=new Map();
    for(const [side,board] of [["before",before],["after",after]]) {
      for(const p of board.parts) {
        const key=JSON.stringify([p.item,p.pkg,p.code,p.mpn,p.method]);
        if(!groups.has(key)) groups.set(key,{item:p.item,pkg:p.pkg,code:p.code,mpn:p.mpn,method:p.method,before:[],after:[]});
        groups.get(key)[side].push(p.ref);
      }
    }
    const quantities=[...groups.values()].filter(x=>x.before.length!==x.after.length)
      .map(x=>({...x,delta:x.after.length-x.before.length}));
    return {added,removed,changed,config,commonPins,rewired,addedPins,removedPins,geometry,quantities};
  }
  function material(part,proposal,catalog) {
    const code=proposal?.code??part.code, mpn=proposal?.mpn??part.mpn;
    const find=(key,id)=>id&&catalog.find(it=>it[key]===id);
    const expected=find("code",part.code)||find("mpn",part.mpn);
    const actual=code?find("code",code):find("mpn",mpn);
    const conflicts=[],pending=[];
    if(!actual) pending.push(code?"本地没有此料号的规格":"缺少可查的候选料号或型号");
    if(actual&&mpn&&actual.mpn!==mpn) conflicts.push("料号与型号不对应");
    if(!part.spec||!expected) pending.push("缺少独立设计要求，不能确认适用性");
    if(proposal&&!part.spec) {
      if(code&&part.code&&code!==part.code) conflicts.push("料号 "+part.code+" → "+code);
      if(mpn&&part.mpn&&mpn!==part.mpn) conflicts.push("型号 "+part.mpn+" → "+mpn);
    }
    if(part.spec&&actual) {
      for(const [name,target] of Object.entries(part.spec)) {
        if(!target) continue;
        const v=actual.fields[name];
        if(!v) pending.push("缺少"+name);
        else if(v!==target) {
          if(name==="额定电压"&&/^\d+(\.\d+)?V$/.test(v)&&/^\d+(\.\d+)?V$/.test(target)&&parseFloat(v)>=parseFloat(target)) continue;
          conflicts.push(name+" "+target+" → "+v);
        }
      }
      if(actual.code!==expected?.code&&!conflicts.length) pending.push("替代料须核对数据手册和焊盘");
    }
    return {code:code||"",mpn:mpn||actual?.mpn||"",conflicts,pending,hardware_verified:false};
  }
  function readBOM(raw,board) {
    const valid=new Set(board.parts.map(p=>p.ref)),items=[];
    for(const row of readCSV(raw)) {
      const ref=row.ref??row["位号"]??row.Designator;
      const code=row.code??row["候选编号"]??row["商城编号"]??row["候选料号"]??row["Supplier Part"]??row["LCSC Part #"];
      const mpn=row.mpn??row["制造商型号"]??row["候选型号"]??row["Manufacturer Part"];
      check(ref&&(code!==undefined||mpn!==undefined),"需要位号和候选编号或制造商型号");
      for(const id of ref.split(/[,，、 ]+/).filter(Boolean)) {
        check(valid.has(id),"当前板上没有 "+id);
        items.push({ref:id,code:code||"",mpn:mpn||""});
      }
    }
    check(items.length>0,"清单缺少位号");
    return unique(items,p=>p.ref,"候选位号");
  }
  return {readCSV,readHarness,readBOM,inspect,template,columns,material,delta,sorted,role,check,unique,textOf};
})();
if(typeof module!=="undefined"&&module.exports) module.exports=Review;
