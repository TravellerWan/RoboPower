"""双路 7S 分电板的独立 PCB 装配评审版，坐标为毫米。"""
import json
from native import SheetFile, compact, key
from robopower import load, save
from model_link import bindings

BASE = dict(partitionId="",groupId=0,locked=False,zIndex=-1)
FONT = dict(layerId=3,fontFamily="default",strokeWidth=5,bold=0,italic=0,
            origin="CENTER_MIDDLE",angle=0,reverse=False,expansion=0,mirror=False,specialColor=None)


def mil(x):
    return round(x/0.0254,5)


MOUNTS = ((5,5),(115,5),(5,77),(115,77))


def add_mechanical(pcb, lock_anchors=False):
    # M3 装配预留。孔位未与实际机构核对。两个铜面留出直径 8 mm 的退让区域。
    for i,(x,y) in enumerate(MOUNTS,1):
        pcb.emit("PAD",key(f"m3_{i}"),groupId=0,netName="",layerId=12,
                 num="",centerX=mil(x),centerY=mil(y),padAngle=0,
                 hole=dict(holeType="ROUND",width=mil(3.2),height=mil(3.2)),
                 defaultPad=dict(padType="ELLIPSE",width=mil(3.2),height=mil(3.2)),
                 specialPad=[],padOffsetX=0,padOffsetY=0,relativeAngle=0,plated=False,
                 padType="NORMAL",topSolderExpansion=2,bottomSolderExpansion=2,
                 topPasteExpansion=None,bottomPasteExpansion=None,locked=lock_anchors,zIndex=-1,
                 connectMode=None,spokeSpace=None,spokeWidth=None,spokeAngle=None,padLen=0)
    # 两层外轮廓均对角部作矩形退让，避免把未验证的金属紧固件接入铜面。
    outline = [(10,1),(110,1),(110,10),(119,10),(119,72),(110,72),
               (110,81),(10,81),(10,72),(1,72),(1,10),(10,10),(10,1)]
    polygon = [mil(10),mil(1),"L"]+[mil(v) for pt in outline[1:] for v in pt]
    for layer in (1,2):
        pcb.emit("POUR",key(f"gnd_plane_{layer}"),**BASE,layerId=layer,netName="GND",
                 name=f"GND_L{layer}",order=layer-1,width=.2,path=[polygon],
                 pourType=dict(pourType="SOLID",fineness=mil(.25)),keepIsland=False)


def make_board(folder, stack, models, rev_c=False, layout=None):
    project=folder/"project"
    path,=project.glob("*.eprj3")
    info=load(path)
    if info["name"]!="RoboPower_2" or info["pcb_count"]:
        raise ValueError("需要全新的双路原理图副本")
    design=load(folder/"design.json")
    pins=design["pins"]
    if pins["J3"]!=["PWR_1","GND","CAN_L","CAN_H"] or pins["J4"]!=["PWR_2","GND","CAN_L","CAN_H"]:
        raise ValueError("该布局仅适用于已验证的双路脚序")
    page,=project.rglob("*.esch2")
    raw=page.read_text(encoding="utf8")
    items={}
    attrs={}
    for line in raw.splitlines():
        h,d=[json.loads(v) for v in line[:-1].split("||",1)]
        if h["type"]=="DOCHEAD" and d["docType"]=="SCH_PAGE":
            lib=raw[:raw.index(line)]
        if h["type"]=="COMPONENT":
            items[h["id"]]=d["attrs"]
        if h["type"]=="ATTR" and d["parentId"] in items:
            attrs.setdefault(d["parentId"],{})[d["key"]]=d["value"]
    board,=info["profile"]["boards"]
    pcb=SheetFile("PCB","RoboPower_Dual",board=board,parent="",zIndex=None)
    for t,k,v in stack:
        pcb.emit(t,k,**v)
    for net in sorted({x for group in pins.values() for x in group}|{""}):
        pcb.emit("NET",compact(["NET",net]),netType=None,specialColor=None,retLine=True,
                 differentialName=None,isPositiveNet=False,equalLengthGroupName=None)
    coords=dict(J1=(14,48),F0=(14,59),Q1=(26.46,59),J9=(14,30),
                F1=(60,59),F2=(86,59),J3=(65,73),J4=(91,73),J2=(45,73),
                JP1=(22,73),R2=(28.08,67),D3=(38.1,66),C2=(42.5,42),
                D1=(30.5,54.5),R1=(23.7,54.5),D2=(31,43),
                C1=(30,37),F7=(34,29),C3=(48,29),U1=(55,22),
                C4=(68,22),F8=(75,22),J8=(76,9),R3=(91,29),
                R4=(95,23),C5=(95,17),J7=(94,9))
    if layout:
        coords=layout.POSITIONS
    angles=layout.ANGLES if layout else {"D3":180,"R1":180}
    if set(coords)!=set(pins):
        raise ValueError(set(coords)^set(pins))
    for index,(comp,orig) in enumerate(items.items(),1):
        data=attrs[comp]
        ref=data["Designator"]
        x,y=coords[ref]
        for i,n in enumerate(pins[ref],1):
            pcb.emit("PAD_NET",compact(["PAD_NET",comp,str(i),"e"+str(i)]),
                     partitionId="",padNet=n,padLen=None,propagationDelay=None,attrsMap={})
        pcb.emit("COMPONENT",comp,**BASE,layerId=1,x=mil(x),y=mil(y),angle=angles.get(ref,0),
                 attrs={**orig,"Reuse Block":"","Group ID":"","Channel ID":f"$1I{index}","Name":data["Name"],
                        "Unique ID":data["Unique ID"]},pinSwap=False,
                 pinSwapInfo={comp+"e"+str(i+1):dict(pinClass="",differentialPairClass="")
                              for i in range(len(pins[ref]))},footprintPrimitives=True)
        for j,k in enumerate(["Device","Footprint","Designator","Name"]):
            pcb.emit("ATTR",comp+"e"+str(30+j),partitionId="",groupID=0,parentId=comp,**FONT,
                     fontSize=38,x=None,y=None,key=k,value=data[k],keyVisible=False,valueVisible=False,locked=False,zIndex=-1)
    lock_anchors = bool(getattr(layout, "lock_anchors", False))
    pcb.emit("POLY",**dict(BASE, locked=lock_anchors),layerId=11,netName="",width=6,
             path=["R",0,mil(82),mil(120),mil(82),0,0],polyType="BOARD_OUTLINE")
    if rev_c:
        add_mechanical(pcb, lock_anchors)
    def route(net,width,*points,layer=1):
        for (x,y),(u,v) in zip(points,points[1:]):
            pcb.emit("LINE",**BASE,layerId=layer,netName=net,width=mil(width),
                     startX=mil(x),startY=mil(y),endX=mil(u),endY=mil(v))
    def via(net,x,y):
        pcb.emit("VIA",**BASE,netName=net,ruleName="",centerX=mil(x),centerY=mil(y),
                 viaType="NORMAL",holeDiameter=mil(.4),viaDiameter=mil(.85),
                 topSolderExpansion=None,bottomSolderExpansion=None,unusedInnerLayers=[],propagationDelay=0)
    labels=layout.draw(route,via) if layout else previous_layout(route,via,rev_c)
    if layout and hasattr(layout,"silk"):
        for (x,y),(u,v),width in layout.silk():
            pcb.emit("LINE",**BASE,layerId=3,netName="",width=mil(width),
                     startX=mil(x),startY=mil(y),endX=mil(u),endY=mil(v))
    for x,y,label,size in labels:
        pcb.emit("STRING",**BASE,**FONT,x=mil(x),y=mil(y),text=label,fontSize=mil(size))
    (project/"pcb").mkdir()
    (project/"pcb"/"RoboPower_Dual.epcb2").write_bytes((lib+pcb.dump()).encode())
    info["profile"]["pcbs"]=pcb.entry(title=pcb.title,board=board,parent_uuid="")
    info["pcb_count"]=1
    save(path,info)
    save(folder/"positions.json",coords)
    bindings(folder,models)


def previous_layout(route,via,rev_c):
    # 主正极沿上层走，功率回流在底层。反接管引脚处必须实测压降和温升。
    route("RAW",4.4,(9,48),(9,59))
    route("FUSED",3.1,(19,59),(20,59),(24,63),(28,63))
    route("FUSED",1.6,(28,63),(29,62),(29,59))
    route("VBUS",1.65,(31.54,59),(35,55.54),(35,50))
    route("VBUS",4.4,(27.2,50),(86,50))
    route("VBUS",2.6,(27.2,50),(24,46.8),(24,38),(21,35),(14,35),(9,30))
    route("GND",3,(19,40),(19,30),layer=2)
    for x in (55,81):
        route("VBUS",3.7,(x,50),(x,59))
    route("PWR_1",3.4,(65,59),(65,73))
    route("PWR_2",3.4,(91,59),(91,73))
    # CAN 主干在电机供电处成对换层，端子支线分别引出。
    for net,y,pin in [("CAN_H",65,3),("CAN_L",67,2)]:
        x=45 if net=="CAN_H" else 50.08
        if net=="CAN_H":
            via(net,x,y)
        route(net,.32,(x,73),(x,y),layer=2 if net=="CAN_H" else 1)
        route(net,.32,(39.2,y),(45 if net=="CAN_H" else 50.08,y),(62,y))
        for cx in (65,91):
            for dx in (-3,3):
                via(net,cx+dx,y)
            route(net,.32,(cx-3,y),(cx+3,y),layer=2)
            end=cx+5.08*pin
            route(net,.32,(cx+3,y),(end,y))
            if net=="CAN_H":
                via(net,end,y)
            route(net,.32,(end,y),(end,73),layer=2 if net=="CAN_H" else 1)
            if cx==65:
                route(net,.32,(end,y),(88,y))
    route("CAN_H",.3,(39.2,65),(22,65),(22,73))
    route("CAN_L",.3,(39.2,67),(29.08,67))
    route("TERM",.3,(27.08,67),(27.08,73))
    via("GND",35.5,66)
    route("GND",.38,(37,66),(35.5,66))
    route("GND",.5,(35.5,66),(35.5,54),layer=2)
    route("GND",3.1,(19,48),(23.5,48),(23.5,54),(96.08,54),layer=2)
    for x in (55.16,70.08,96.08):
        if x==55.16:
            route("GND",.8,(59,54),(59,62),(55.16,65.84),(55.16,73),layer=2)
        else:
            route("GND",2.6,(x,54),(x,73),layer=2)
    route("GATE",.35,(26.46,59),(26.46,56.5),(28,56.5),(32,56.5),(32,54.5))
    route("GATE",.35,(26.46,56.5),(25.2,55.24),(25.2,54.5))
    route("VBUS",.45,(29,54.5),(29,50))
    via("GND",20.5,54.5)
    route("GND",.45,(22.2,54.5),(20.5,54.5))
    route("GND",.5,(20.5,54.5),(23.5,54.5),layer=2)
    route("VBUS",2.1,(27.2,50),(27.2,43))
    route("VBUS",2.3,(40,50),(40,42))
    route("GND",2,(34.8,43),(34.8,40))
    for x in (34.2,35.4):
        via("GND",x,40)
    route("GND",1.4,(34.2,40),(35.4,40),layer=2)
    route("GND",2.5,(19,48),(19,40),(33,40),(36,37),(45,37),(45,42),layer=2)
    route("VBUS",.8,(27.2,43),(27.2,38.8),(29,37),(29,32.5),(32.5,29))
    via("GND",32.5,37)
    route("GND",.5,(31,37),(32.5,37))
    route("GND",.6,(32.5,37),(32.5,40),layer=2)
    route("AUX_IN",.9,(35.5,29),(46.5,29),(46.5,27),(55,27),(55,22))
    route("GND",.6,(49.5,29),(57.54,29),(57.54,22))
    via("GND",57.54,29)
    route("GND",1.25,(45,40),(57.54,40),(57.54,22),layer=2)
    route("BUCK5",.85,(60.08,22),(60.08,27),(66.5,27),(66.5,22),(66.5,19),(73.5,19),(73.5,22))
    via("GND",69.5,24)
    route("GND",.7,(69.5,22),(69.5,24))
    route("GND",1.2,(57.54,22),(57.54,16),(69.5,16),(81.08,16),(81.08,9),layer=2)
    route("GND",1.2,(69.5,16),(69.5,24),layer=2)
    route("CTRL5",.95,(76.5,22),(76,21.5),(76,9))
    route("VBUS",.5,(86,50),(86,33),(90,29))
    route("VSENSE",.3,(92,29),(94,27),(94,9))
    for y in (23,17):
        route("GND",.4,(96,y),(99.08,y))
    route("GND",.5,(99.08,23),(99.08,9))
    route("GND",.8,(81.08,16),(99.08,16),(99.08,9),layer=2)
    labels=[(14,41,"J1   +   XT60   -"),(14,64,"F0  MAIN"),(30,64,"Q1"),(14,24,"J9  BRAKE"),
            (60,54,"F1  EXT"),(86,54,"F2  EXT"),(72.62,80,"J3    +   -   L   H"),
            (98.62,80,"J4    +   -   L   H"),(50,80,"J2    H   L   G"),(24,80,"JP1  END"),
            (28,69,"R2"),(38,63,"D3"),(42.5,35,"C2  + / -"),(30,52.6,"D1 K"),(24,52.6,"R1"),
            (31,47,"D2"),(30,35,"C1"),(34,27,"F7"),(48,31,"C3"),(57.5,15,"U1  DC/DC"),
            (66,26,"C4"),(75,24,"F8"),(78.5,2,"J8   5V   G"),(91,31,"R3"),(95,25,"R4"),
            (95,19,"C5"),(96.5,2,"J7  ADC  G"),(25,18,"R O B O P O W E R"),
            (25,13,"7S    /    DUAL    /    CAN"),(25,8,"REV B    -    EVALUATION ONLY")]
    if rev_c:
        labels=[(x,y,label.replace("REV B","REV C")) for x,y,label in labels]
        labels.extend([(73,43,"PWR1   /   PWR2      8 A TOTAL BUDGET"),
                       (76,38,"7S ONLY     20 - 29.4 V      CTRL 5 V"),
                       (9,35.5,"+"),(19,35.5,"-"),(9,53,"+"),(19,53,"-")])
    return [(x,y,label,2 if y==18 else 1.05) for x,y,label in labels]
