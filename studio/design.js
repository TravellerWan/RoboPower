"use strict";
// 扩展和体验页复用模板规则及导出格式。
const clean = text => String(text ?? "").replace(/[&<>"']/g, s => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[s]));
const fmt = (n, places = 3) => Number.isFinite(n) ? String(+n.toFixed(places)) : "—";
const clone = x => JSON.parse(JSON.stringify(x));
const signalNames = {J8:"5 V 输出",J10:"使能与故障",J7:"ADC 采样"};
const validNumber = (x,min,max) => Number.isFinite(x) && x>=min && x<=max;
function csvText(rows) {
  return "\ufeff"+rows.map(row=>row.map(x=>'"'+String(x??"").replaceAll('"','""')+'"').join(",")).join("\r\n")+"\r\n";
}
function toSpec(o) {
  if(o.mode==="plan") return o;
  const spec=clone(data.presets);
  spec.voltage=o.voltage;
  spec.branches=Number(o.mode);
  spec.assembly_profile=o.profile;
  for(const [i,key] of ["control_5v","motor_io","adc"].entries()) {
    const ref=data.roles[i];
    if(o.compact.includes(ref)) spec.connector_plan[key].board_family=data.compact_codes[ref];
  }
  spec.connector_plan.motor.field_family=o.motor;
  spec.connector_plan.can_in.field_family=o.can;
  if (o.smt.length||o.manual.length) spec.assembly={manual_refs:o.manual,smt_refs:o.smt};
  spec.loads=o.loads;
  if(Object.keys(o.installation).length) spec.installation=o.installation;
  return spec;
}
function validate(o) {
  if(o.mode==="plan") {
    if(!Number.isInteger(o.branches)||!validNumber(o.branches,1,8)) return "支路数应为 1 到 8 的整数";
    if(!validNumber(o.voltage,1,100)||!validNumber(o.supply_a,.1,200)||!validNumber(o.branch_dc_a,0,200))
      return "电压应为 1–100 V，总电流 0.1–200 A，每路需求 0–200 A";
    if(!validNumber(o.reserve_a,0,200)||o.reserve_a>=o.supply_a) return "预留电流需要小于电源总电流";
    if(!Array.isArray(o.labels)||o.labels.length!==o.branches||o.labels.some(s=>typeof s!=="string"||!/^(\p{L}|\p{N})/u.test(s)||s.length>24||/[\n\r\t\0]/.test(s))) return "支路名称请以汉字、数字或字母开头，最多 24 个字符";
    if(o.channels!==undefined&&(!Array.isArray(o.channels)||o.channels.length!==o.branches||
      o.channels.some(ch=>!ch||Object.keys(ch).length!==2||!validNumber(ch.current_a,0,200)||typeof ch.signal!=="string"||!Object.hasOwn(data.signal_hints,ch.signal)))) return "每路需指定电流和信号类型";
    if(new Set(o.labels).size!==o.labels.length) return "各支路需要不同的名称";
    return "";
  }
  if(!validNumber(o.voltage,20,29.4)) return "7S 模板允许 20–29.4 V，其他电压请用通用规划";
  const l=o.loads;
  if (Array.isArray(l)||Array.isArray(o.installation)) return "负载和安装信息需要参数对象";
  for(const [k,v] of Object.entries(l)) {
    if(!Number.isFinite(v)||v<0||v>=1e9||(v===0&&!["external_cap_uf","motor_path_drop_v","regen_j"].includes(k))) return "请检查电流、时间和负载范围。未知项可留空。";
  }
  if(l.control_5v_a>.6) return "5 V 输出超过 0.60 A 筛查上限，请减小负载或另选电源";
  if(l.branch_peak_a<l.branch_dc_a) return "峰值电流不能小于持续电流";
  if(Math.max(l.branch_dc_a||0,l.branch_peak_a||0)*Number(o.mode)>data.limits.motor_screen_a)
    return `电机合计超过 4.5 A。按 ${o.mode} 路等分，每路持续和峰值都不能超过 ${fmt(4.5/Number(o.mode))} A。`;
  if(o.installation.bus_off_ohm!==undefined&&!validNumber(o.installation.bus_off_ohm,54,66)) return "断电 H/L 阻值超出 54–66 Ω，检查两端终端及线束";
  if(o.installation.fuse_ambient_c!==undefined&&!validNumber(o.installation.fuse_ambient_c,-40,100)) return "保险温度筛查支持 −40 到 100 °C";
  const temp=o.installation.fuse_ambient_c;
  if(temp!==undefined) {
    const idx=[-40,-20,0,20,40,60,80,100].findIndex(t=>temp<=t);
    if((l.branch_dc_a??4.5/Number(o.mode))>[3,2.8,2.7,2.5,2.4,2.2,2,1.8][idx]) return "支路超过该温度下保险候选的筛查电流";
  }
  return "";
}
function unchanged(o) {
  return o.mode!=="plan" && o.voltage===29.4 && o.profile===data.base.profile && o.motor===data.base.motor && o.can===data.base.can
    && !o.manual.length&&!o.smt.length&&!Object.keys(o.loads).length&&!Object.keys(o.installation).length;
}
function statusFor(o) {
  if(o.mode==="plan") return overLimit(o)?"需求超出预算，导出的规划会标出缺口。":"只分配电流和线束，不生成电路。";
  if(o.voltage-(o.loads.motor_path_drop_v||0)<24) return "预计电机端低于 24 V，不保证启动。5 V 支路独立带电。";
  if(o.voltage<data.limits.voltage_thresholds.uv_recover_v.high) return "可能处于欠压或迟滞区，不能保证电机启动。";
  if(o.mode==="4") return "仅生成四路原理图、接线和工艺清单，未布四路 PCB。";
  if(o.compact.length) return "换座后须在嘉立创重铺铜并运行 DRC · 未做实物验证";
  return "电机默认关闭 · 5 V 独立供电 · 未做实物验证";
}
function portTarget(ref,o) {
  if(ref==="J1") return "板侧 XT60 公头引线 → 电池母头";
  if(ref==="J2") return "5.08 mm 端子 → "+data.can[o.can];
  if(/^J[3456]$/.test(ref)) return "5.08 mm 端子 → "+data.motors[o.motor];
  if(data.roles.includes(ref)) return (o.compact.includes(ref)?"XH 2.50 mm":"5.08 mm 端子")+" → 控制板 XH 线束";
  if(ref==="J9") return "接外部制动吸收器";
  if(ref==="JP1") return "端点才接入 120 Ω，默认断开";
  if(ref.startsWith("F")) return "外接直流保险，须验证分断能力";
  return "";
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
const labelFor = ref => data.titles[ref] || state.view?.rows.find(r=>r.ref===ref)?.item || ref;
const bits = () => data.roles.map(ref=>$("port"+ref).value).join("");
function channelsOf(o) {
  return o.channels||Array.from({length:o.branches},()=>({current_a:o.branch_dc_a,signal:"CAN"}));
}
function requiredSum(o) {
  return o.channels?o.channels.reduce((sum,ch)=>sum+ch.current_a,0):o.branch_dc_a*o.branches;
}
function overLimit(o) {
  return o.mode==="plan" && requiredSum(o)-(o.supply_a-o.reserve_a)>.0000005;
}
function method(row) {
  if(row.method==="external_harness") return "external";
  if(state.manual.includes(row.ref)) return "hand";
  if(state.smt.includes(row.ref)) return "smt";
  if(data.tht.includes(row.ref)||$("profile").value==="hand_assembly") return "hand";
  return row.method.startsWith("jlc_smt")?"smt":"hand";
}
const methodLabels={external:"外接",smt:"嘉立创 SMT",hand:"手焊"};
function portRefs() {
  return Object.keys(state.view.pins).filter(ref=>ref.startsWith("J")||ref.startsWith("F")).sort((a,b)=>{
    const kind=k=>k.startsWith("J")?0:1;
    return kind(a)-kind(b)||a.localeCompare(b,"en",{numeric:true});
  });
}
function planRows(o) {
  const list=channelsOf(o);
  return [["支路","输入 V","每路需求 A","等分预算 A","信号","合计需求 A","可用 A","超额 A","待核实"],...o.labels.map((ref,i)=>
    [ref,o.voltage,list[i].current_a,fmt((o.supply_a-o.reserve_a)/o.branches,6),list[i].signal,fmt(requiredSum(o),6),
      fmt(o.supply_a-o.reserve_a,6),fmt(Math.max(0,requiredSum(o)-o.supply_a+o.reserve_a),6),data.signal_hints[list[i].signal]])];
}
function wireRows(o) {
  return [["板端","功能","脚号","网络","线束要求"],...portRefs().flatMap(ref=>
    state.view.pins[ref].map((net,i)=>[ref,labelFor(ref),i+1,net,portTarget(ref,o)]))];
}
function listRows(filter) {
  return state.view.rows.filter(r=>filter==="all"||method(r)===filter);
}
function bomRows(filter) {
  return [["位号","设计标值","封装","装配分组","候选编号","候选型号","复查事项"],...listRows(filter).map(r=>
    [r.ref,r.item,r.package,methodLabels[method(r)],r.supplier_part,r.manufacturer_part,r.risks.join("；")])];
}
async function packageFiles(o,project) {
  const current=state.view;
  const files={
    "design_spec.json":JSON.stringify(toSpec(o),null,2),
    "wiring.csv":csvText(wireRows(o)),
    "production_review.csv":csvText(bomRows("all")),
    "smt_bom.csv":csvText(bomRows("smt")),
    "hand_assembly.csv":csvText(bomRows("hand")),
    "external_harness.csv":csvText(bomRows("external")),
    "READ_ME.md":`# RoboPower · 分电板模板工程

请先解压完整目录，用嘉立创专业版打开 project 下的 .eprj3。${o.mode==="2"?"双路板含原理图、PCB、泪滴与双层地铜。":"本版仅有四路原理图和接线表。"}

本次输入工况为 ${o.voltage} V。${statusFor(o)} 电机合计按 4.5 A 筛查，5 V 控制输出按 0.60 A 筛查。
板端脚序见 wiring.csv。设备端需断电逐针核对。控制板与 USB 供电须防反灌，外接保险和 J9 制动吸收必须独立验证。
定制导出只调整输入工况文字和装配、接线清单。需要完整保护筛查与文件校验，可使用仓库中的 start_robopower.cmd 载入 design_spec.json 再生成。
换座或改板应重新在嘉立创中铺铜并运行 DRC。未经实物验证，禁止直接投产和带载。
`};
  if(o.mode==="2"&&current.svg) {
    files["board.svg"]=current.svg;
    files["layout_check.json"]=JSON.stringify(current.layout_check,null,2);
  }
  const unpacked=project.stream().pipeThrough(new DecompressionStream("gzip"));
  const contents=await new Response(unpacked).json();
  for(const [name,src] of Object.entries(contents)) {
    if(!/^project\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_-]+\.(?:eprj3|ecfg|esch2|epcb2)$/.test(name)) throw Error("工程路径无效");
    if(name.endsWith(".esch2")) {
      if(!src.includes("29.4 V   CASE")) throw new Error("原理图版本不匹配，请使用本地工作台");
      files[name]=src.replace("29.4 V   CASE",String(o.voltage)+" V   CASE");
    } else files[name]=src;
  }
  return files;
}
