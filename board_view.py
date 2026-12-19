"""用原生 PCB 的坐标、焊盘和丝印生成可交互的二维工程视图。无外部字体、模型或网络。"""
from __future__ import annotations

from html import escape
import math
from pathlib import Path

from pcb_geometry import Board, read_board

NETS = {
    "power": ("RAW", "FUSED", "COMMON_S", "SENSE_P", "VBUS", "PWR_1", "PWR_2"),
    "can": ("CAN_H", "CAN_L", "TERM"),
    "aux": ("AUX_IN", "AUX_F", "BUCK5", "CTRL5", "ILIM", "AUX_FLT"),
    "ground": ("GND",),
}
COLORS = {"power":"#f9ac52", "aux":"#58e7ad", "can":"#55dafa", "ground":"#bba2ff", "signal":"#d7e798"}
TITLES = {
    "J1":"电池输入", "J2":"CAN 主干", "J3":"电机 1", "J4":"电机 2", "J7":"母线采样",
    "J8":"控制板供电", "J9":"外接制动", "J10":"使能与故障", "JP1":"终端跳线",
    "U1":"5 V 降压", "U2":"母线保护", "U3":"5 V 限流", "Q1":"输入 MOS", "Q2":"输出 MOS",
    "R8":"电流采样", "C2":"母线储能", "D1":"输入瞬态保护", "D2":"母线瞬态保护",
    "D3":"CAN 输入保护", "D4":"电机 1 CAN 保护", "D5":"电机 2 CAN 保护",
    "F0":"外接主保险", "F1":"电机 1 外接保险", "F2":"电机 2 外接保险", "F7":"辅助外接保险",
}


def group(net):
    return next((k for k,names in NETS.items() if net in names),"signal")


def body_size(ref, count=2, pitch=5.08):
    # 投影包络用于快速筛查，实物图纸、插头和工具空间需另行复核。
    if ref in ("J1","J9") or ref.startswith("F"):
        return 0,0,0,0
    if ref == "JP1":
        return 1.27,0,5.08,2.54
    if ref.startswith("J"):
        dx = (count-1)*pitch/2
        if pitch < 3:
            return dx,0,2*dx+5.8,6.4
        return dx,0,2*dx+5.8,10.7
    if ref in ("Q1","Q2"):
        return 0,.65 if ref == "Q1" else -.65,10.2,4.55
    if ref == "U1":
        return 2.54,-1.1,12.2,8.65
    sizes = {"C2":(10.05,10.05), "U2":(3,3.1), "U3":(2.9,1.6), "D1":(7.2,6.0),
             "D2":(7.2,6.0), "D6":(4.6,3.95), "R8":(6.3,3.2), "C3":(3.2,2.5),
             "C6":(3.2,2.5), "C4":(3.2,1.6), "C10":(3.2,1.6), "R11":(1.25,2)}
    return 0,0,*sizes.get(ref, (2.9,1.35) if ref.startswith("D") else (2,1.25))


def body_box(board, ref):
    x,y,angle,name=board.components[ref]
    pads = [v for k,v in board.pads.items() if k.startswith(ref+"-") and v[4]]
    pitch = round(math.dist(pads[0][:2],pads[1][:2]),4)
    dx,dy,w,h = body_size(ref,len(pads),pitch)
    return x+dx-w/2,y+dy-h/2,x+dx+w/2,y+dy+h/2


def svg(board: Board, prefix="rp", mode="assembly"):
    from copper_d3 import flatten,FILL_UNIT,spread_mm
    if mode not in ("assembly","top","bottom"):
        raise ValueError("未知图层")
    visible = {"top":1,"bottom":2,"assembly":0}[mode]
    w,h = board.width,board.height
    rows=[]
    add=rows.append

    def paint(name):
        return f"url(#{prefix}-{name})"

    def contour(paths,unit):
        rings = []
        for path in paths:
            pts = flatten(path,unit)
            rings.append("M"+" ".join(f"{u:.4f},{h-v:.4f}" for u,v in pts)+"Z")
        return "".join(rings)

    def rect(x,y,width,height,fill,r=.08,stroke="",line=.08):
        edge = f' stroke="{stroke}" stroke-width="{line}"' if stroke else ""
        add(f'<rect x="{x:.3f}" y="{h-y-height:.3f}" width="{width:.3f}" height="{height:.3f}" '
            f'rx="{r}" fill="{fill}"{edge}/>')

    def circle(x,y,r,fill,stroke="",sw=.12):
        edge = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        add(f'<circle cx="{x:.3f}" cy="{h-y:.3f}" r="{r}" fill="{fill}"{edge}/>')

    def line(a,b,width,col):
        add(f'<path d="M{a[0]:.3f} {h-a[1]:.3f} L{b[0]:.3f} {h-b[1]:.3f}" '
            f'stroke="{col}" stroke-width="{width}" stroke-linecap="round"/>')

    def lettering(x,y,s,size,col="#f0fffa"):
        add(f'<text x="{x:.3f}" y="{h-y:.3f}" fill="{col}" font-size="{size*1.12:.3f}" '
            f'font-family="Consolas,monospace" font-weight="bold" text-anchor="middle" '
            f'dominant-baseline="central" xml:space="preserve">{escape(s)}</text>')

    add(f'<svg xmlns="http://www.w3.org/2000/svg" class="pcb {mode}" viewBox="-.4 -.4 {w+.8} {h+.8}" '
        f'role="img" aria-label="RoboPower 双路分电板正视图"><defs>')
    for name,a,b in (
        ("mask","#105449","#063f3a"), ("tin","#f6fbfb","#95a4ac"), ("gold","#ffde8b","#d59d43"),
        ("dark","#384954","#141e25"), ("blue","#2598c5","#0c5983"), ("plastic","#edf3f5","#adbdc7"),
        ("metal","#dbe5ea","#84939f"), ("chip","#303f45","#172329"), ("tan","#e1ab65","#a67242"),
    ):
        add(f'<linearGradient id="{prefix}-{name}" x1="0%" x2="30%" y1="0%" y2="100%">'
            f'<stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>')
    add('</defs>')
    add('<style>.pcb .plane{opacity:.19}.pcb .plane.l2{opacity:.045}'
        '.pcb.top .l2,.pcb.bottom .l1,.pcb.top .body,.pcb.bottom .body,.pcb.bottom .smd,'
        '.pcb.top .printing,.pcb.bottom .printing{display:none}'
        '.pcb.top .plane.l1,.pcb.bottom .plane.l2{opacity:.86}'
        '.pcb.top .route path,.pcb.bottom .route path{stroke:var(--net)}'
        '.pcb.top .route .edge,.pcb.bottom .route .edge{display:none}'
        '.pcb.top .drop path,.pcb.bottom .drop path{fill:var(--net)}</style>')
    rect(0,0,w,h,"#0e2332" if visible else paint("mask"),0,"#245349",.22)
    for parent,entries in board.fills.items():
        layer=board.borders[parent]["layerId"]
        color="#2e856d" if layer==1 else "#25678f"
        spread=spread_mm(board.borders[parent])
        add(f'<g stroke="{color}" stroke-width="{2*spread:.4f}" stroke-linejoin="round" class="plane l{layer}" data-layer="{layer}" fill="{color}" fill-rule="evenodd">')
        for record in entries:
            add(f'<path d="{contour(record["path"],FILL_UNIT)}"/>')
        add('</g>')
    for x,y in board.holes:
        circle(x,y,3.99,"#063830","#47887c",.12)
        circle(x,y,2.35,"none","#b6dcd1",.16)
        circle(x,y,1.6,"#172828","#031f1e",.18)
        circle(x,y-.11,1.44,"#e4ecee")
    for layer in (2,1):
        for key in (*NETS, "signal"):
            add(f'<g class="route {key} l{layer}" data-layer="{layer}" data-netgroup="{key}" style="--net:{COLORS[key]}">')
            segs=[p for p in board.pieces if p.layer==layer and p.kind=="track" and group(p.net)==key]
            add('<g class="edge">')
            for part in segs:
                line(part.a,part.b,part.radius*2+.30,"#073931" if layer==1 else "#114842")
            add('</g>')
            for part in segs:
                color = "#236d5b" if layer==1 else "#26645e"
                if key=="can":
                    color="#66ddca"
                add(f'<g data-net="{escape(part.net)}"><title>{escape(part.net)} · {part.radius*2:g} mm</title>')
                line(part.a,part.b,part.radius*2,color)
                add('</g>')
            add('</g>')
    lookup = {piece.native_id:piece.name for piece in board.pieces}
    for record in board.teardrops.values():
        layer,net=record["layerId"],record["netName"]
        key=group(net)
        base="#66ddca" if key=="can" else ("#236d5b" if layer==1 else "#26645e")
        ref=lookup[record["refs"][1]]
        add(f'<g class="drop l{layer} {key}" data-net="{escape(net)}" data-pad="{escape(ref)}" '
            f'style="--net:{COLORS[key]}"><title>{escape(ref)} · {escape(net)} 泪滴</title>'
            f'<path fill="{base}" d="{contour([record["path"]],.0254)}"/></g>')
    for item in board.pieces:
        if item.kind=="via":
            circle(*item.a,item.radius,"#93b4a9","#032d2b",.09)
            circle(*item.a,item.drill/2,"#092b2a")
    add('<g class="printing">')
    for a,b,d in board.silk:
        line(a,b,d,"#c9f5e7")
    for x,y,label,size in board.text:
        lettering(x,y,label,size)
    add('</g>')
    for ref,(x,y,angle,item) in board.components.items():
        desc = escape(TITLES.get(ref,item))
        pads = [(name,v) for name,v in board.pads.items() if name.startswith(ref+"-")]
        add(f'<g class="part" data-ref="{ref}" aria-label="{ref} {desc}"><title>{ref}  {desc}</title>')
        for name,(cx,cy,pw,ph,net,rectangular,drill) in pads:
            side="through" if drill else "smd"
            add(f'<g class="pin {side}" data-net="{escape(net)}"><title>{name} · {escape(net)}</title>')
            if rectangular:
                rect(cx-pw/2,cy-ph/2,pw,ph,paint("tin"),.05,"#20313a")
            else:
                rect(cx-pw/2,cy-ph/2,pw,ph,paint("gold"),min(pw,ph)/2,"#193f39",.09)
                if drill:
                    length=ph-pw+drill
                    rect(cx-drill/2,cy-length/2,drill,length,"#102024",drill/2,"#ac773e",.16)
                    rect(cx-drill/2+.09,cy-length/2+.06,drill-.18,length-.18,"#e4ecee",drill/2)
            add("</g>")
        left,bottom,right,top=body_box(board,ref)
        bw,bh=right-left,top-bottom
        if bw:
            add('<g class="body">')
            if ref == "C2":
                circle(x+.18,y-.25,5.08,"#082722")
            else:
                rect(left+.18,bottom-.38,bw+.14,bh+.12,"#082722",.26)
            if ref=="JP1":
                rect(left,bottom,bw,bh,paint("dark"),.28)
                for _,(px,py,*_) in pads:
                    rect(px-.33,py-.33,.66,.66,paint("gold"))
            elif ref.startswith("J"):
                small = bh<8
                base = "plastic" if small else "blue"
                rect(left,bottom,bw,bh,paint(base),.36,"#0b3137",.18)
                rect(left+.17,top-.49,bw-.34,.29,"#b9ecf2",.07)
                if not small:
                    side = 1 if ref in ("J2","J3","J4") else -1
                    rect(left+.3,y+side*3.85-.45,bw-.6,.9,"#074664",.1)
                for i,(_,(px,py,*_)) in enumerate(pads):
                    if small:
                        rect(px-1.02,y-1.6,2.04,3.2,"#637785",.2)
                        rect(px-.34,y-.34,.68,.68,paint("gold"))
                    else:
                        rect(px-2.23,y-2.85,4.46,5.7,"#136c99",.2,"#51b0d4",.09)
                        circle(px,y,1.94,"#133245")
                        circle(px-.07,y+.05,1.68,paint("tin"),"#344952",.07)
                        line((px-1.15,y-.68),(px+1.02,y+.65),.38,"#566873")
                        line((px-1.17,y-.82),(px+1.0,y+.5),.082,"#f6ffff")
                        rect(px-1.25,y+side*3.98-.28,2.5,.56,"#102f42")
                rect(left+.15,bottom+.20,bw-.30,.14,"#409ac0" if not small else "#fbffff")
            elif ref=="C2":
                circle(x,y,5.02,"#142327","#061514",.22)
                circle(x,y,4.08,paint("tin"),"#344a4e",.26)
                for theta in (math.pi/2,-math.pi/6,math.pi*7/6):
                    line((x,y),(x+3.7*math.cos(theta),y+3.7*math.sin(theta)),.125,"#7c8d92")
                rect(x+3.7,y-1.8,.6,3.6,"#e9eeee",.18)
                lettering(x+4.05,y,"−",1.1,"#233236")
            elif ref.startswith("Q"):
                rect(left,bottom,bw,bh,paint("chip"),.22)
                rect(left,top-1.2 if ref=="Q1" else bottom,bw,1.2,paint("tin"))
                lettering(x,y,"MOS",.78,"#bdc9cb")
            elif ref=="U1":
                rect(left,bottom,bw,bh,paint("chip"),.47,"#0e1d24",.18)
                rect(left+.36,bottom+.38,bw-.72,bh-.76,"none",.35,"#465764",.12)
                lettering(x+2.54,y-.2,"DC / DC",1.04)
                lettering(x+2.54,y-2.45,"5 V",1.18,"#a1d6c9")
            else:
                rect(left,bottom,bw,bh,paint("tan" if ref.startswith("C") else "chip"),.11)
                if ref in ("D2","D6"):
                    rect(left+.62,bottom,.6,bh,paint("tin"))
                if ref=="R8":
                    lettering(x,y,"R008",1.2,"#dbedef")
                if ref in ("U2","U3"):
                    px,py,*_=board.pads[ref+"-1"]
                    circle(px,y+(py-y)*.45,.17,"#f0e4b7")
            add('</g>')
        add('</g>')
    add('</svg>')
    return "".join(rows)


if __name__ == "__main__":
    import sys
    Path(sys.argv[2]).write_text(svg(read_board(Path(sys.argv[1]))), encoding="utf8")
