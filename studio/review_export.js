"use strict";
// 复核证据与生产 BOM 分开，避免错误示例进入贴片清单。
function evidenceCsv(rows) {
  return csvText(rows.map(row=>row.map(x=>typeof x==="string"&&/^[\s]*[=\-+@\t\r]/.test(x)?"'"+x:x)));
}
function downloadCable(p,rows) {
  const records=[Review.columns,...rows.map(row=>Review.columns.map(k=>row[k]))];
  fileDownload("RoboPower_harness.csv",evidenceCsv(records),"text/csv;charset=utf-8");
}
function exportReview() {
  if(!rv.board||rv.working) return;
  const d=Review.delta(rv.base,rv.board),items=materialRows();
  const cables=rv.board.parts.filter(p=>roomForCable(p)&&(rv.harness.has(rvWireKey(p))||rv.tab==="cable"&&rv.ref===p.ref))
    .map(p=>{
      const c=getCable(p);
      return {ref:p.ref,source:c.source,direction:c.direction||"未确认",...Review.inspect(p,c.rows)};
    });
  const brief=b=>({name:b.name,source:b.source,warnings:b.warnings,parts:b.parts.length,pins:pinCount(b),settings:b.settings});
  const report={version:1,generated:new Date().toISOString(),hardware_verified:false,native_drc_performed:false,
    before:brief(rv.base),after:brief(rv.board),trace_screen:rv.board.layout?traceScreen(rv.board):undefined,layout_check:rv.source?undefined:state.view?.layout_check,parameter_warning:rv.source?"未评估外部板供电":validate(options()),changes:d,harness:cables,history:rv.history.slice(-100),proposal:rv.provenance,
    materials:items.map(({p,m,reviewed,proposed})=>({ref:p.ref,item:p.item,design_code:p.code,design_mpn:p.mpn,method:p.method,spec:p.spec,reviewed,proposed,...m}))};
  const hx=[["位号","板端脚号","网络","预期功能","设备脚号","设备端功能","结果","设备视角","来源"]];
  for(const c of cables) for(const row of c.rows)
    hx.push([c.ref,row.board_pin,row.net,row.expected,row.device_pin,row.device_signal,row.issue||"数据一致，未实测",c.direction,c.source]);
  const mx=[["位号","设计标值","装配","设计候选","对照料号","型号","冲突","待核","已阅","对照表含此行"],...report.materials.map(r=>
    [r.ref,r.item,r.method,r.design_code,r.code,r.mpn,r.conflicts.join(" / "),r.pending.join(" / "),r.reviewed?"是":"否",r.proposed?"是":"否"])];
  const dx=[["位号","改动","原版 A","新版 B","单位"]];
  for(const row of d.changed) for(const r of row.details) dx.push([row.ref,r.name,r.from,r.to,r.unit]);
  for(const ref of d.added) dx.push([ref,"新增","",rvPart(ref).item,""]);
  for(const ref of d.removed) dx.push([ref,"移除",rvPart(ref,rv.base).item,"",""]);
  for(const r of d.config) dx.push(["参数",r.name,r.from,r.to,""]);
  const qty=[["设计标值","封装","料号","型号","工艺","原数量","新数量","增减","原位号","新位号"],
    ...d.quantities.map(r=>[r.item,r.pkg,r.code,r.mpn,r.method,r.before.length,r.after.length,r.delta,r.before.join(" "),r.after.join(" ")])];
  const conflicts=cables.reduce((sum,c)=>sum+c.conflicts,0);
  const info=`# RoboPower 复核记录

比较 A 和 B 版本可识别的字段。元件新增 ${d.added.length}，移除 ${d.removed.length}，修改 ${d.changed.length}，同一位号同一脚号改网 ${d.rewired}。
当前核线记录覆盖 ${cables.length} 个接口，有 ${conflicts} 条待处理接线。未列出的线束未检查。
物料冲突 ${items.filter(x=>x.m.conflicts.length).length} 项，待核 ${items.filter(x=>x.m.pending.length).length} 项。已阅仅表示用户做过标记。
参数提醒　${report.parameter_warning||"仅通过当前界面参数筛查，不能据此放行。"}
详见 review.json、harness.csv、changes.csv、quantities.csv 和 materials.csv。导出表以文本方式保护特殊开头的单元格，原始值见 JSON。
本次为软件复核，未做原生 DRC、实物核线或硬件验证。打开的板图未写回，复核包禁止用于生产下单。
PCB 只比较受支持的元件、引脚和几何字段。铜区、泪滴、曲线、三维模型及完整制造规则需在编辑器复查。
`;
  const files={"README.md":info,"review.json":JSON.stringify(report,null,2),"harness.csv":evidenceCsv(hx),
    "quantities.csv":evidenceCsv(qty),"materials.csv":evidenceCsv(mx),"changes.csv":evidenceCsv(dx)};
  fileDownload("RoboPower_review.zip",storedZip(files),"application/zip");
  message("已导出复核记录 · "+cables.length+" 个接口 · "+conflicts+" 条接线待处理");
}
