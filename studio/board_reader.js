"use strict";
// 只读解析专业版文本板图，跳过的图元不参与比较。保留真实脚号，未编号定位孔单列。
function readNative(source,name="本地 PCB") {
  const R=typeof module!=="undefined"&&module.exports?require("./review_core.js"):Review;
  const {check,textOf,unique,sorted}=R;
  const str=v=>textOf(v??"",160);
  const id=x=>{check(typeof x==="string"&&x.length>0&&x.length<=256,"无效对象编号");return x;};
  const round=n=>Math.round(n*1e4)/1e4;
  const mm=n=>{check(Number.isFinite(n)&&Math.abs(n)<1e7,"坐标超出支持范围");return n*.0254;};
  const dim=n=>{check(n>0,"无效尺寸");return round(mm(n));};
  const add=(m,k,v,t)=>{check(!m.has(k),"重复的"+t);m.set(k,v);};
  const pos=(x,y)=>[round(mm(x)),round(mm(y))];
  const bodies=new Map(),attrs=new Map(),fps=new Map(),nets=new Map();
  const layout={tracks:[],holes:[],vias:[],outline:null};
  const skipped=new Set(),warnings=[];
  let doc="",fp,pcbCount=0,unlinked=0,count=0,padsTotal=0;
  check(typeof source==="string"&&source.length<=12582912,"请选择 12 MB 以内的 .epcb2 文本板图");
  for(const match of source.matchAll(/[^\r\n]+/g)) {
    const line=match[0].trim();
    if(!line) continue;
    const k=line.indexOf("||");
    check(++count<=90000&&k>0&&line.endsWith("|"),"第 "+count+" 行格式不符，请选择 .epcb2 文件");
    let h,v;
    try {
      h=JSON.parse(line.slice(0,k));v=JSON.parse(line.slice(k+2,-1));
    } catch {throw Error("第 "+count+" 行缺少有效 JSON");}
    const t=h?.type;
    check(typeof t==="string"&&v&&typeof v==="object","第 "+count+" 行对象不完整");
    if(t==="DOCHEAD") {
      doc=v.docType;
      if(doc==="FOOTPRINT") {
        fp={pads:[],title:""};
        add(fps,id(v.uuid),fp,"封装");
      }
      if(doc==="PCB") check(++pcbCount===1,"一次只支持一张板图");
      continue;
    }
    if(doc==="FOOTPRINT") {
      if(t==="PAD") fp.pads.push({key:id(h.id),v});
      if(t==="META") fp.title=str(v.title);
      continue;
    }
    if(doc!=="PCB") continue;
    if(t==="COMPONENT") {
      check(v.layerId===1&&Number.isInteger(v.angle??0)&&((v.angle??0)%90===0)&&!v.mirror,
            "暂只支持顶面、未镜像、90° 整数倍旋转的元件");
      add(bodies,id(h.id),v,"元件");
      check(bodies.size<=1500,"当前限制 1500 个位号");
    } else if(t==="ATTR") {
      if(!["Designator","Footprint","Name","Manufacturer Part","Supplier Part","Value"].includes(v.key)) continue;
      if(!attrs.has(v.parentId)) attrs.set(v.parentId,new Map());
      add(attrs.get(v.parentId),v.key,str(v.value),"元件属性 "+v.key);
    } else if(t==="PAD_NET") {
      const tuple=JSON.parse(h.id);
      check(Array.isArray(tuple)&&tuple.length===4&&tuple[0]==="PAD_NET","不支持此焊盘网络标识");
      const [_,comp,no,pad]=tuple;
      add(nets,JSON.stringify([id(comp),str(no),id(pad)]),str(v.padNet),"焊盘网络");
    } else if(t==="LINE"&&[1,2].includes(v.layerId)) {
      let a=pos(v.startX,v.startY),b=pos(v.endX,v.endY);
      if(a[0]>b[0]||a[0]===b[0]&&a[1]>b[1]) [a,b]=[b,a];
      layout.tracks.push([v.layerId,str(v.netName),...a,...b,dim(v.width)]);
      check(layout.tracks.length<=18000,"直线铜段数量超过 18000");
    } else if(t==="VIA") {
      layout.vias.push([...pos(v.centerX,v.centerY),dim(v.holeDiameter),dim(v.viaDiameter),str(v.netName)]);
      check(layout.vias.length<=5000,"过孔数超出范围");
    } else if(t==="PAD"&&!v.plated&&v.hole) {
      layout.holes.push([...pos(v.centerX,v.centerY),dim(v.hole.width),dim(v.hole.height),v.padAngle||0]);
    } else if(t==="POLY"&&v.polyType==="BOARD_OUTLINE"&&v.path?.[0]==="R") {
      const [,x,y,w,h]=v.path;
      if(layout.outline) skipped.add("多重板框");
      else layout.outline=[...pos(x,y-h),dim(w),dim(h)];
    } else if(!["ATTR","META","LAYER","LAYER_PHYS","RULE","CANVAS","NET","STRING","ACTIVE_LAYER"].includes(t)) {
      if(t!=="LINE"||v.layerId!==3) skipped.add(textOf(t,48));
    }
  }
  check(pcbCount===1&&bodies.size,"找不到有效 PCB 和元件，请从工程目录选择 .epcb2");
  const parts=[];
  for(const [key,v] of bodies) {
    const get=k=>attrs.get(key)?.get(k)||str(v.attrs?.[k]);
    const ref=get("Designator"),pkg=fps.get(get("Footprint"));
    check(ref&&pkg?.pads.length,"位号或内嵌封装不完整 "+ref);
    const x=mm(v.x),y=mm(v.y),angle=((v.angle||0)%360+360)%360;
    const pins=[];
    for(const {key:pad,v:r} of pkg.pads) {
      check(++padsTotal<=8192,"焊盘超过 8192 个");
      const no=str(r.num),lookup=JSON.stringify([key,no,pad]);
      const shape=r.defaultPad;
      const theta=(angle+(r.padAngle??0))%360;
      check(!r.padOffsetX&&!r.padOffsetY&&Number.isFinite(theta)&&theta%90===0&&
        [1,12].includes(r.layerId)&&["RECT","OVAL","ELLIPSE"].includes(shape?.padType),
        ref+" 存在未支持的焊盘形状、偏移、旋转或层");
      const dx=mm(r.centerX),dy=mm(r.centerY);
      const [ox,oy]=[[dx,dy],[-dy,dx],[-dx,-dy],[dy,-dx]][angle/90];
      const px=round(x+ox),py=round(y+oy);
      if(!no) {
        if(r.hole) layout.holes.push([px,py,dim(r.hole.width),dim(r.hole.height),theta]);
        else skipped.add("未编号无孔焊盘");
        continue;
      }
      const drill=r.hole?dim(Math.min(r.hole.width,r.hole.height)):0;
      if(r.hole&&r.hole.width!==r.hole.height) skipped.add("电气槽孔长边");
      if(!nets.has(lookup)) unlinked++;
      const net=nets.get(lookup)??"";
      nets.delete(lookup);
      pins.push({no,net,x:px,y:py,w:dim(theta%180?shape.height:shape.width),
        h:dim(theta%180?shape.width:shape.height),layer:r.layerId,shape:shape.padType,drill});
    }
    unique(pins,p=>p.no,ref+" 的脚号");
    parts.push({ref,x:round(x),y:round(y),angle,pkg:pkg.title||get("Footprint"),item:get("Value")||get("Name"),
      mpn:get("Manufacturer Part"),code:get("Supplier Part"),pins:pins.sort((a,b)=>sorted(a.no,b.no))});
  }
  unique(parts,p=>p.ref,"位号");
  check(!nets.size,"存在 "+nets.size+" 条无法绑定的焊盘网络记录");
  if(unlinked) warnings.push(unlinked+" 个脚未找到 PAD_NET，网络留空");
  if(!layout.outline) warnings.push("按焊盘范围显示，缺少矩形板框");
  if(skipped.size) warnings.push("未比较 "+[...skipped].slice(0,10).join("、"));
  return {name,source:"epcb2",parts:parts.sort((a,b)=>sorted(a.ref,b.ref)),layout,warnings};
}
if(typeof module!=="undefined"&&module.exports) module.exports=readNative;
