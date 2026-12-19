"""读取当前项目生成的嘉立创原生焊盘和线段。只对显式铜做几何筛查，不代替覆铜后的 DRC。"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
import json
import math
from pathlib import Path

from can_review import audit_can
from dual_audit import CONTRACT_D
from robopower import load

Point = tuple[float, float]
EPS = 0.00001


def mm(x):
    return round(x * 0.0254, 5)


def rotate(x, y, angle):
    if angle % 90:
        raise ValueError("仅支持直角旋转的封装")
    return ((x, y), (-y, x), (-x, -y), (y, -x))[int(angle / 90) % 4]


@dataclass
class Copper:
    name: str
    net: str
    layer: int
    a: Point
    b: Point
    radius: float
    rect: bool = False
    drill: float = 0
    kind: str = "track"
    native_id: str = ""

    @property
    def box(self):
        x, y = self.a
        u, v = self.b
        r = self.radius
        return min(x,u)-r, min(y,v)-r, max(x,u)+r, max(y,v)+r


@dataclass
class Board:
    pieces: list[Copper] = field(default_factory=list)
    components: dict = field(default_factory=dict)
    pads: dict = field(default_factory=dict)
    text: list = field(default_factory=list)
    silk: list = field(default_factory=list)
    holes: list = field(default_factory=list)
    width: float = 0
    height: float = 0
    planes: list = field(default_factory=list)
    borders: dict = field(default_factory=dict)
    teardrops: dict = field(default_factory=dict)
    fills: dict = field(default_factory=dict)

    def add_pad(self, ref, comp, rec, net, native_id):
        x, y, angle, _ = self.components[ref]
        dx, dy = rotate(mm(rec["centerX"]), mm(rec["centerY"]), angle)
        cx, cy = round(x + dx, 5), round(y + dy, 5)
        shape = rec["defaultPad"]
        w, h = mm(shape["width"]), mm(shape["height"])
        theta = angle + rec["padAngle"]
        if theta % 90 or rec.get("padOffsetX") or rec.get("padOffsetY"):
            raise ValueError("不支持此焊盘方向或偏置")
        if theta % 180:
            w, h = h, w
        name = ref + "-" + (rec["num"] or comp)
        rectangular = shape["padType"] == "RECT"
        if shape["padType"] not in ("ELLIPSE", "OVAL", "RECT") or (
                shape["padType"] == "ELLIPSE" and w != h):
            raise ValueError(f"{name} 的焊盘形状未建模")
        r = 0 if rectangular else min(w, h) / 2
        a, b = (cx-w/2+r, cy-h/2+r), (cx+w/2-r, cy+h/2-r)
        hole = rec.get("hole")
        drill = mm(min(hole["width"], hole["height"])) if hole else 0
        if rec["layerId"] not in (1, 12) or (rec["layerId"] == 12 and not rec["plated"]):
            raise ValueError("不支持的焊盘层")
        copper = Copper(name, net, rec["layerId"], a, b, r, rectangular, drill, "pad", native_id)
        if name in self.pads:
            raise ValueError("重复焊盘 " + name)
        self.pads[name] = (cx, cy, w, h, net, rectangular, drill)
        self.pieces.append(copper)


def read_board(folder: Path) -> Board:
    pcb, = (folder / "project").rglob("*.epcb2")
    board = Board()
    footprints, components, attributes, nets = defaultdict(list), {}, defaultdict(dict), {}
    scope = ""
    for line in pcb.read_text(encoding="utf-8-sig").splitlines():
        header, raw = line.removesuffix("|").split("||", 1)
        h = json.loads(header)
        kind, ident = h["type"], h.get("id")
        if kind == "DOCHEAD":
            doc = json.loads(raw)
            scope, uid = doc["docType"], doc["uuid"]
        if scope == "FOOTPRINT" and kind == "PAD":
            footprints[uid].append((ident, json.loads(raw)))
        if scope != "PCB":
            continue
        v = json.loads(raw)
        if kind == "ATTR":
            attributes[v["parentId"]][v["key"]] = v["value"]
        elif kind == "COMPONENT":
            if v["layerId"] != 1:
                raise ValueError("当前筛查仅支持正面器件")
            components[ident] = v
        elif kind == "PAD_NET":
            _, part, number, pad = json.loads(ident)
            if (part,number,pad) in nets:
                raise ValueError("重复焊盘网络记录")
            nets[part,number,pad] = v["padNet"]
        elif kind == "LINE":
            seg = ((mm(v["startX"]), mm(v["startY"])), (mm(v["endX"]), mm(v["endY"])))
            if v["layerId"] == 3:
                board.silk.append((*seg, mm(v["width"])))
            elif v["layerId"] in (1, 2):
                net = v["netName"]
                board.pieces.append(Copper(f"{net}@{seg[0]}", net, v["layerId"], *seg, mm(v["width"])/2, native_id=ident))
            else:
                raise ValueError("未知线段层")
        elif kind == "VIA":
            p = mm(v["centerX"]), mm(v["centerY"])
            board.pieces.append(Copper(f"过孔{p}", v["netName"], 12, p, p, mm(v["viaDiameter"])/2,
                                       drill=mm(v["holeDiameter"]), kind="via", native_id=ident))
        elif kind == "STRING":
            board.text.append((mm(v["x"]), mm(v["y"]), v["text"], mm(v["fontSize"])))
        elif kind == "PAD":
            if v["plated"] or v["netName"] or mm(v["hole"]["width"]) != 3.2:
                raise ValueError("未知安装孔形式")
            board.holes.append((mm(v["centerX"]), mm(v["centerY"])))
        elif kind == "POLY" and v["polyType"] == "BOARD_OUTLINE":
            if v["path"][0] != "R" or v["path"][1] != 0 or v["path"][2] != v["path"][4]:
                raise ValueError("板框不符合矩形模板")
            board.width, board.height = map(mm, v["path"][3:5])
        elif kind == "POUR":
            board.planes.append((v["layerId"], v["netName"]))
            board.borders[ident] = v
        elif kind == "TEARDROP":
            if ident in board.teardrops:
                raise ValueError("重复泪滴")
            board.teardrops[ident] = v
        elif kind == "POURED":
            label, parent = json.loads(ident)
            if label != "POURED" or parent in board.fills:
                raise ValueError("填充标识重复或错误")
            board.fills[parent] = v["pourFill"]
    for comp, value in components.items():
        attrs = attributes[comp]
        ref = attrs["Designator"]
        if ref in board.components:
            raise ValueError("重复位号 " + ref)
        board.components[ref] = (mm(value["x"]), mm(value["y"]), value["angle"], attrs["Name"])
        pads = footprints.get(attrs["Footprint"])
        if not pads:
            raise ValueError("未找到封装 " + ref)
        for pad_id, pad in pads:
            signal = nets.pop((comp, pad["num"], pad_id)) if pad["num"] else ""
            board.add_pad(ref, pad_id, pad, signal, comp + pad_id)
    if nets:
        raise ValueError("存在未绑定焊盘")
    return board


def point_seg(p, a, b):
    x, y = a
    dx, dy = b[0]-x, b[1]-y
    if not dx and not dy:
        return math.dist(p, a)
    t = max(0, min(1, ((p[0]-x)*dx+(p[1]-y)*dy)/(dx*dx+dy*dy)))
    return math.hypot(p[0]-x-dx*t, p[1]-y-dy*t)


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def line_gap(a, b, c, d):
    if cross(a,b,c)*cross(a,b,d) < 0 and cross(c,d,a)*cross(c,d,b) < 0:
        return 0
    return min(point_seg(a,c,d), point_seg(b,c,d), point_seg(c,a,b), point_seg(d,a,b))


def box_gap(a, b):
    x,y,u,v = a
    i,j,k,l = b
    return math.hypot(max(0,i-u,x-k), max(0,j-v,y-l))


def gap(first, second):
    if not first.rect and not second.rect:
        return line_gap(first.a, first.b, second.a, second.b) - first.radius - second.radius
    if first.rect and second.rect:
        return box_gap(first.box, second.box)
    rect, line = (first, second) if first.rect else (second, first)
    x,y,u,v = rect.box
    if any(x <= i <= u and y <= j <= v for i,j in (line.a,line.b)):
        return -line.radius
    corners = ((x,y),(u,y),(u,v),(x,v),(x,y))
    return min(line_gap(line.a,line.b,a,b) for a,b in zip(corners,corners[1:])) - line.radius


def centre(board, pin):
    return board.pads[pin][:2]


def measure(board):
    """在走线中心线上量测有明确端点的支路，焊盘上的线从中心算起。"""
    from can_review import shortest
    graph = defaultdict(list)
    segments = [c for c in board.pieces if c.kind == "track"]
    nodes = defaultdict(set)
    for c in segments:
        nodes[c.net, c.layer].update((c.a,c.b))
    # 只有同网金属化孔中心可以换层。平面长度不含孔壁垂直距离。
    for c in board.pieces:
        if c.layer == 12 and c.net:
            p = centre(board,c.name) if c.kind == "pad" else c.a
            for side,other in ((1,2),(2,1)):
                nodes[c.net, side].add(p)
                graph[c.net,side,p].append(((c.net,other,p),0))
    for c in segments:
        ps = sorted((math.dist(c.a,p),p) for p in nodes[c.net, c.layer] if point_seg(p,c.a,c.b) < EPS)
        for (_,a),(_,b) in zip(ps, ps[1:]):
            for s,t in ((a,b),(b,a)):
                graph[c.net,c.layer,s].append(((c.net,c.layer,t), math.dist(s,t)))

    def length(u, v):
        net = board.pads[u][4]
        if net != board.pads[v][4]:
            raise ValueError("测量端点异网")
        return shortest(graph,(net,1,centre(board,u)),(net,1,centre(board,v)))

    pairs = [("U2-9","R8-1"), ("U2-8","R8-2"), ("U2-10","Q1-1"), ("U2-10","Q2-1"),
             ("U2-1","Q1-2"), ("U2-1","C8-1"), ("R8-2","C1-1"), ("U3-1","C9-1"),
             ("U3-5","R12-1"), ("U3-6","C10-1"), ("J1-1","F0-1"),
             ("F1-2","J3-1"), ("F2-2","J4-1"), ("U1-3","C4-1")]
    pairs.extend((f"J{n}-{pin}",f"D{n+1}-{i}") for n in (2,3,4)
                 for pin,i in ([(1,2),(2,1)] if n == 2 else [(3,2),(4,1)]))
    result = {}
    for first,last in pairs:
        try:
            result[first + "/" + last] = length(first,last)
        except ValueError:
            result[first + "/" + last] = None
    return result


def audit(folder: Path):
    board = read_board(folder)
    faults = []
    if (board.width,board.height) != (120,82) or sorted(board.holes) != [(5,5),(5,77),(115,5),(115,77)]:
        faults.append("板框或安装孔改变")
    if sorted(board.planes) != [(1,"GND"),(2,"GND")]:
        faults.append("双面 GND 铺铜区域缺失")
    expected = {p:n for n,terms in CONTRACT_D.items() for p in terms.split()}
    actual = {k:v[4] for k,v in board.pads.items() if v[4]}
    if expected != actual:
        faults.append("焊盘与独立网表不符 " + str(sorted(set(expected.items()) ^ set(actual.items()))[:5]))
    pieces = board.pieces
    roots = list(range(len(pieces)))
    boxes = [item.box for item in pieces]

    def find(i):
        while roots[i] != i:
            roots[i] = roots[roots[i]]
            i = roots[i]
        return i

    minimum = float("inf")
    edge = mount = float("inf")
    for i, piece in enumerate(pieces):
        x,y,u,v = boxes[i]
        rim = min(x, y, board.width-u, board.height-v)
        edge = min(edge, rim)
        if rim < .5-EPS:
            faults.append(f"{piece.name} 距板边 {rim:.3f}")
        for hole in board.holes:
            space = gap(piece, Copper("", "", 12, hole, hole, 0))
            mount = min(mount,space)
            if space < 4-EPS:
                faults.append(f"{piece.name} 进入螺钉退让区 {hole}")
        if piece.kind == "track":
            dx,dy = (abs(a-b) for a,b in zip(piece.a,piece.b))
            # 允许 1:2 和 2:1 斜线构成三条射线互为钝角的 Y 形分流。
            if not piece.net or piece.radius*2 < .203-EPS or (dx+dy < EPS) or (
                    min(dx,dy)>EPS and min(abs(dx-dy),abs(2*dx-dy),abs(dx-2*dy))>EPS):
                faults.append(f"异常线段 {piece.name} {piece.b}")
    for i,j in combinations(range(len(pieces)),2):
        a,b = pieces[i],pieces[j]
        if a.layer != b.layer and 12 not in (a.layer,b.layer):
            continue
        if box_gap(boxes[i],boxes[j]) > max(.21,minimum):
            continue
        g = gap(a,b)
        if a.net == b.net and a.net:
            if g <= EPS:
                roots[find(i)] = find(j)
        else:
            minimum = min(g,minimum)
            if g < .20-EPS:
                faults.append(f"{a.name} / {b.name} 异网间距 {g:.4f} mm")
    groups = defaultdict(lambda:defaultdict(list))
    for i,item in enumerate(pieces):
        if item.net:
            groups[item.net][find(i)].append(item.name)
    for net, by_root in groups.items():
        if len(by_root) > 1:
            faults.append(f"{net} 分成 {len(by_root)} 段 " + str([v[:2] for v in by_root.values()]))
    positions = {ref:list(row[:2]) for ref,row in board.components.items()}
    if any(v[2] for k,v in board.components.items() if k in ("J2","J3","J4")):
        faults.append("CAN 端子方向不支持现有量测")
    if positions != load(folder/"positions.json"):
        faults.append("原生器件坐标与装配表不同")
    paths = measure(board)
    faults.extend("缺少中心线路径 " + key for key,value in paths.items() if value is None)
    return dict(passed=not faults, errors=faults, connected_networks=sum(len(g)==1 for g in groups.values()),
                pins=len(actual), components=len(positions), tracks=sum(c.kind=="track" for c in pieces),
                min_spacing_mm=round(minimum,5), edge_mm=round(edge,4), mount_centre_mm=round(mount,4),
                paths_mm=paths, can=audit_can(folder), native_drc=False, hardware_released=False,
                scope="显式走线、焊盘和过孔的二维几何筛查。未计算实际铺铜、3D、热或阻抗。")


if __name__ == "__main__":
    import sys
    report = audit(Path(sys.argv[1]))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(int(not report["passed"]))
