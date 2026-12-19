from pathlib import Path
import json
import time
import uuid


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def key(name):
    return uuid.uuid5(uuid.NAMESPACE_URL, "robopower/v1/" + name).hex[:16]


class SheetFile:
    """按专业版目录工程规范依次输出独立文档。"""
    def __init__(self, kind, title, **kwargs):
        self.id = key(kind + title)
        self.title = title
        self.stamp = int(time.time() * 1000)
        self.lines = []
        self.emit("DOCHEAD", docType=kind, uuid=self.id, client=key("client"),
                  version=str(self.stamp), updateTime=self.stamp, editVersion="2.3.0", user={})
        self.emit("META", "META", title=title, source="", **kwargs)

    def emit(self, kind, tag=None, **body):
        index = len(self.lines)
        header = {"type": kind}
        if index:
            tag = tag or key(self.id + str(index))
            header.update(id=tag, ticket=index)
        self.lines.append(compact(header) + "||" + compact(body) + "|\n")
        return tag

    def dump(self):
        return "".join(self.lines)

    def entry(self, **kwargs):
        return {self.id: dict(uuid=self.id, source="", version=str(self.stamp),
                              updateTime=self.stamp, **kwargs)}

    def annotate(self, content, x=None, y=None, size=10, parent=None, field=None, **extra):
        values = dict(value=content, x=x, y=y, rotation=0, fontFamily=None, fontSize=size,
                      fontWeight=False, italic=False, underline=False, strikeout=False,
                      fillColor=None, zIndex=len(self.lines), **extra)
        if field:
            self.emit("ATTR", parentId=parent, key=field, keyVisible=False, valueVisible=x is not None,
                      color=None, align="CENTER_MIDDLE", locked=False, **values)
        else:
            self.emit("TEXT", color="#15566B", align="LEFT_MIDDLE", **values)


def symbol_data(name, labels, prefix, package=None):
    # 引脚按数据手册的编号排列，左侧向下，右侧向上。
    sym = SheetFile("SYMBOL", name, description="", tags=[], docType=2)
    sym.emit("CANVAS", "CANVAS", originX=0, originY=0)
    small = len(labels) == 2 and prefix in ("R", "C", "D", "F")
    half = (len(labels) + 1) // 2
    width, height = (20, 7) if small else (55, (half-1)*15+15)
    # 小器件引脚固定在十单位网格上，外框为符号留出极性标记空间。
    if small:
        height = 16
    part = sym.emit("PART", BBOX=[-width, -height, width, height], title="")
    def shape(pts):
        sym.emit("POLY", partId=part, groupId="", locked=False, zIndex=len(sym.lines),
                 points=[dict(x=x, y=y) for x,y in pts], closed=False, strokeColor=None,
                 strokeStyle="SOLID", fillColor=None, strokeWidth=1, fillStyle="NONE",
                 startShape=None, endShape=None)
    if small and prefix == "C":
        for side in (-1,1):
            shape([(side*20,0),(side*4,0)])
            shape([(side*4,-10),(side*4,10)])
        if labels[0]=="+":
            shape([(-15,-9),(-9,-9)])
            shape([(-12,-12),(-12,-6)])
    elif small and prefix == "D":
        if "TVS" in name:
            # 双向 TVS 使用对称反串符号。
            shape([(-20,0),(-13,0),(-13,-9),(0,0),(-13,9),(-13,0)])
            shape([(20,0),(13,0),(13,-9),(0,0),(13,9),(13,0)])
            shape([(-4,-9),(0,-9),(0,9),(4,9)])
        else:
            shape([(-20,0),(-8,0)])
            shape([(-12,-9),(-8,-9),(-8,9),(-4,9)])
            shape([(-8,0),(8,-9),(8,9),(-8,0)])
            shape([(8,0),(20,0)])
    elif small:
        shape([(-20,-7),(20,-7),(20,7),(-20,7),(-20,-7)])
        if prefix=="F":
            shape([(-20,0),(20,0)])
    else:
        shape([(-width,-height),(width,-height),(width,height),(-width,height),(-width,-height)])
    points = []
    for n,label in enumerate(labels):
        side = -1 if n < half else 1
        row = n if side < 0 else len(labels)-1-n
        x, y = side*(width+20), row*30-(half-1)*15
        pin = sym.emit("PIN", partId=part, groupId="", locked=False, zIndex=len(sym.lines),
                       x=x, y=y, length=20, rotation=0 if side<0 else 180, color=None,
                       pinShape="NONE", display=True)
        sym.annotate(label, None if small else side*29, None if small else y, 9, pin, "Pin Name", partId=part)
        sym.annotate(str(n+1), side*(width+10), y-7, 8, pin, "Pin Number", partId=part)
        sym.annotate("Passive", parent=pin, field="Pin Type", partId=part)
        points.append((x,y,side))
    sym.annotate(name, parent="", field="Name", partId=part)
    sym.annotate(prefix+"?", parent="", field="Designator", partId=part)
    def link(doc):
        return compact(dict(uuid=doc.id, name=doc.title, source=""))
    props = {"Symbol":sym.id,"SymbolName":link(sym),"Name":name,"Designator":prefix+"?",
             "Add into BOM":"yes","Convert to PCB":"yes" if package else "no"}
    if package:
        props.update(Footprint=package.id, FootprintName=link(package))
    dev = SheetFile("DEVICE", name, attributes=props, tags=[], images=[])
    return sym.dump() + (package.dump() if package else "") + dev.dump(), part, props, dev.id, link(dev), points, height


class Project:
    def __init__(self, title):
        self.title = title
        self.board = key(title+"-board")
        self.cfg = SheetFile("SCH", title, board=self.board, zIndex=None)
        self.page = SheetFile("SCH_PAGE", title+"_01", schematic=self.cfg.id, zIndex=1)
        self.page.emit("CANVAS","CANVAS",originX=0,originY=0)
        self.library = {}
        self.pins = {}

    def add(self, ref, name, labels, nets, x, y, package=None):
        if ref in self.pins or len(labels) != len(nets):
            raise ValueError(ref)
        if name not in self.library:
            self.library[name] = symbol_data(name,labels,ref[0],package)
        _, part, props, device, link, points, height = self.library[name]
        # 确保所有网络端点落在十单位栅格上。
        x += (-x-points[0][0]) % 10
        y += (-y-points[0][1]) % 10
        page = self.page
        comp = page.emit("COMPONENT", key(self.title+ref), partId=part, x=x, y=y, rotation=0,
                         isMirror=False, attrs=dict(DeviceName=link, Devices="[]", Footprints="[]",
                         Symbols="[]"), zIndex=len(page.lines))
        unique = "rp"+ref
        for attr,value in dict(props, Device=device, **{"Unique ID":unique}).items():
            if attr not in ("Name","Designator","SymbolName","FootprintName"):
                page.annotate(value, parent=comp, field=attr)
        page.annotate(ref, x, y-height-31, 12, comp,"Designator")
        page.annotate(name, x, y-height-16, 10, comp,"Name")
        for net,(dx,dy,sign) in zip(nets,points):
            line = page.emit("WIRE", zIndex=len(page.lines))
            page.emit("LINE", lineGroup=line, startX=x+dx, startY=y+dy, endX=x+dx+sign*80,
                      endY=y+dy, strokeWidth=1, strokeStyle="SOLID", strokeColor=None,
                      fillColor=None, fillStyle=None)
            page.annotate(net,x+dx+sign*43,y+dy-8,10,line,"NET")
        self.pins[ref] = nets
        return comp, device, link, unique

    def write(self, folder, pcb=None):
        # 多个阻值共用同一封装，只写一次。
        chunks = {}
        for block,*_ in self.library.values():
            for section in block.split('{"type":"DOCHEAD"}||')[1:]:
                doc_key = json.loads(section.split("|",1)[0])["uuid"]
                chunks[doc_key] = '{"type":"DOCHEAD"}||'+section
        lib = "".join(chunks.values())
        dest = folder / "sch" / self.title
        dest.mkdir(parents=True, exist_ok=False)
        (dest / (self.title+".ecfg")).write_bytes(self.cfg.dump().encode())
        (dest / (self.page.title+".esch2")).write_bytes((lib+self.page.dump()).encode())
        if pcb:
            (folder/"pcb").mkdir()
            (folder/"pcb"/(pcb.title+".epcb2")).write_bytes((lib+pcb.dump()).encode())
        profile = dict(boards={self.board:dict(uuid=self.board,title=self.title,zIndex=1)},
                       schematics=self.cfg.entry(name=self.title, board=self.board),
                       sheets=self.page.entry(title=self.page.title, schematic_uuid=self.cfg.id,zIndex=1),
                       pcbs=pcb.entry(title=pcb.title,board=self.board,parent_uuid="") if pcb else {},
                       panels={},simulations={},simSchematics={})
        index = dict(name=self.title, format="folder", profile=profile, archive=False, cbb_project=0,
                     config=dict(defaultSheet="",settings={}), boards=[], ticket=1, g_ticket=1,
                     pcb_count=int(bool(pcb)), content="",thumb="",default_sheet="",branch_uuid="",
                     block_symbol_attrs_groups={})
        (folder/(self.title+".eprj3")).write_text(json.dumps(index,indent=2),encoding="utf8")


def footprint(name, pads, signal_count=None):
    """焊盘按脚号从 1 开始，尺寸用毫米。长圆孔沿 Y 轴。"""
    def mil(d):
        return round(d/0.0254,5)
    package = SheetFile("FOOTPRINT",name,description="",tags=[])
    package.emit('CANVAS','CANVAS',**{'originX': 0, 'originY': 0, 'unit': 'mm', 'gridXSize': 5, 'gridYSize': 5, 'snapXSize': 5, 'snapYSize': 5, 'altSnapXSize': 1, 'altSnapYSize': 1, 'gridType': 'GRID', 'multiGridType': 'NONE', 'multiGridRatio': 5, 'highlightValue': 0.5, 'layerBrightness': 'NORMAL'})
    for i,(x,y,w,h,drill) in enumerate(pads,1):
        slot = isinstance(drill,tuple)
        hole = None
        shape = dict(padType="RECT", width=mil(w),height=mil(h),radius=0)
        if slot:
            hole = dict(holeType="SLOT",width=mil(drill[1]),height=mil(drill[0]))
            shape = dict(padType="OVAL",width=mil(h),height=mil(w))
        elif drill:
            shape = dict(padType="ELLIPSE",width=mil(w),height=mil(h))
            hole = dict(holeType="ROUND",width=mil(drill),height=mil(drill))
        package.emit("PAD",f"e{i}",groupId=0,netName="",layerId=12 if drill else 1,
                     num=str(i) if signal_count is None or i<=signal_count else "",centerX=mil(x),centerY=mil(y),padAngle=90 if slot else 0,
                     hole=hole,defaultPad=shape,specialPad=[],padOffsetX=0,padOffsetY=0,
                     relativeAngle=0,plated=True,padType="NORMAL",topSolderExpansion=2,
                     bottomSolderExpansion=2,topPasteExpansion=None,bottomPasteExpansion=None,
                     locked=False,zIndex=-1,connectMode=None,spokeSpace=None,spokeWidth=None,
                     spokeAngle=None,padLen=0)
    return package
