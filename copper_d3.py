"""D3 原生泪滴与 GND 多边形。生成和复读均以目录工程中的实际铜为准。"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path

from shapely import LineString, Point, Polygon, box, union_all, STRtree
from shapely.geometry.polygon import orient

from copper import merge_copper
from native import compact
from pcb_geometry import centre, read_board

MIL = .0254
# 本版专业版的 POURED 轮廓采用 10 mil 单位，边框和 TEARDROP 仍为 mil。
FILL_UNIT = 10 * MIL
CLEAR = .20
FILL_GAP = .32
WEB = .20
PLANE_MIN = .254
ANCHOR = .003
DETAIL = 20


def uid(name):
    return hashlib.sha256(("RoboPower-D3/" + name).encode("utf8")).hexdigest()[:16]


def flatten(path, unit=MIL):
    """仅解析本工具生成的闭合折线，拒绝把未知指令误画成直线。"""
    if len(path)<9 or path[2]!="L" or len(path)%2 != 1:
        raise ValueError("非 D3 折线轮廓")
    values = path[:2]+path[3:]
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
        raise ValueError("轮廓包含未知指令")
    pts = [(x*unit,y*unit) for x,y in zip(values[::2],values[1::2])]
    if math.dist(pts[0],pts[-1]) > .00001:
        raise ValueError("轮廓未闭合")
    return pts


def encode(coords, unit=MIL):
    values = [round(n/unit,6) for xy in coords for n in xy]
    return values[:2]+["L"]+values[2:]


def shape(piece):
    if piece.rect:
        return box(*piece.box)
    spine = Point(piece.a) if piece.a==piece.b else LineString([piece.a,piece.b])
    return spine.buffer(piece.radius,quad_segs=DETAIL)


def in_layer(piece, layer):
    return piece.layer in (layer,12)


def objects(board):
    result = {p.native_id:(p,shape(p)) for p in board.pieces}
    if len(result)!=len(board.pieces) or "" in result:
        raise ValueError("铜图元标识缺失或重复")
    return result


def taper(p, q, pad, radius):
    """肩部埋入焊环，曲线收尾与原线相切。线段过短或焊盘过窄时直接跳过。"""
    length = math.dist(p,q)
    if length<=.32:
        return
    dx,dy = (q[0]-p[0])/length,(q[1]-p[1])/length

    def xy(t,v):
        return (p[0]+t*dx-v*dy,p[1]+t*dy+v*dx)

    along = pad.intersection(LineString([p,xy(8,0)])).length
    if length-along < .23:
        return
    shoulder = along*.56
    lateral = pad.intersection(LineString([xy(shoulder,-8),xy(shoulder,8)]))
    if lateral.is_empty:
        return
    room = min(math.dist(xy(shoulder,0),pt) for pt in (lateral.coords[0],lateral.coords[-1]))
    width = min(room*.93, radius*2.9, radius+.63)
    if width-radius < .095:
        return
    end = min(length-.04, along+max(.37,2.05*(width-radius)))
    if end-shoulder < 1.25*(width-radius):
        return
    def side(sign):
        return [xy(shoulder+(end-shoulder)*t/9,
                   sign*(radius+(width-radius)*(1-t/9)**2)) for t in range(10)]
    poly = Polygon(side(1)+side(-1)[::-1])
    if poly.is_valid and poly.area > .02:
        return poly


class Nearby:
    """只精算邻近异网图元。两层分开建树，过孔与通孔同时入树。"""
    def __init__(self, items, drops=()):
        self.entries = {}
        self.tree = {}
        for side in (1,2):
            data = [(a.net,g) for a,g in items.values() if in_layer(a,side)]
            data.extend((r["netName"],Polygon(flatten(r["path"]))) for r in drops if r["layerId"]==side)
            self.entries[side] = data
            self.tree[side] = STRtree([g for n,g in data])

    def distance(self, net, side, poly, limit):
        nearby = self.tree[side].query(poly,predicate="dwithin",distance=limit)
        return min((poly.distance(g) for i in nearby
                    for n,g in (self.entries[side][i],) if n!=net),default=limit)


def build_teardrops(board, items):
    targets = defaultdict(list)
    for item,g in items.values():
        if item.kind=="track" or not item.net:
            continue
        # R8 保持独立的细取样支路，U2/U3 的细间距引脚不扩铜。
        if item.name.split("-")[0] in ("R8","U2","U3"):
            continue
        point = centre(board,item.name) if item.kind=="pad" else item.a
        for side in (1,2):
            if in_layer(item,side):
                targets[side,item.net,point].append((item,g))
    result = {}
    obstacles = Nearby(items)
    for track,trace in items.values():
        if track.kind!="track":
            continue
        key = track.layer,track.net
        for p,q in ((track.a,track.b),(track.b,track.a)):
            for pad,land in targets.get((*key,p),()):
                poly = taper(p,q,land,track.radius)
                if poly is None or poly.difference(land).difference(trace).area < .004:
                    continue
                if obstacles.distance(track.net,track.layer,poly,.23) < CLEAR+.015:
                    continue
                refs = [track.native_id,pad.native_id]
                result[uid("drop/"+"/".join(refs))] = dict(
                    partitionId="",netName=track.net,layerId=track.layer,
                    path=encode(orient(poly,-1).exterior.coords),groupId=0,refs=refs,locked=False)
    return result


def polygons(geom):
    if geom.geom_type=="Polygon":
        if not geom.is_empty:
            yield geom
    elif hasattr(geom,"geoms"):
        for child in geom.geoms:
            yield from polygons(child)


def layer_objects(board, items, layer):
    ground, blockers = [],[]
    for p,g in items.values():
        if in_layer(p,layer):
            (ground if p.net=="GND" else blockers).append(g)
    for row in board.teardrops.values():
        if row["layerId"]==layer:
            (ground if row["netName"]=="GND" else blockers).append(Polygon(flatten(row["path"])))
    return union_all(ground),union_all(blockers)


def reliefs(items,layer,spread):
    # 控制与信号插座、低电流贴片焊盘留十字连接。主电源回路的过孔和大焊盘直连。
    gaps = []
    for p,pad in items.values():
        if p.kind!="pad" or p.net!="GND" or not in_layer(p,layer):
            continue
        if p.name.split("-")[0] in ("J1","J3","J4","J9","D1","D2","C2","U1"):
            continue
        x,y = pad.centroid.coords[0]
        d = (.27 if p.drill else .235) - spread
        cross = union_all([box(x-d,y-6,x+d,y+6),box(x-6,y-d,x+6,y+d)])
        gaps.append(pad.buffer(.34+spread).difference(cross))
    return union_all(gaps)


def outline(row):
    if (row["netName"]!="GND" or row["keepIsland"] or len(row["path"])!=1 or
            row["layerId"] not in (1,2) or row["pourType"]["pourType"]!="SOLID"):
        raise ValueError("不支持的铺铜边界")
    boundary = Polygon(flatten(row["path"][0]))
    if not boundary.is_valid:
        raise ValueError("边界无效")
    return boundary


def spread_mm(row):
    # 嘉立创把 SOLID 轮廓按填充精度半径扩展。0.25 mm 的精度会向两侧各延伸 0.125 mm。
    val = row["pourType"]["fineness"]*MIL/2
    if not math.isclose(val,.125,abs_tol=.00001):
        raise ValueError("铺铜精度和离线模板不一致")
    return round(val,5)


def build_fills(board, items):
    data = {}
    for parent,row in board.borders.items():
        layer = row["layerId"]
        ground,other = layer_objects(board,items,layer)
        spread=spread_mm(row)
        region = outline(row).buffer(-spread-.012)
        region = region.difference(other.buffer(FILL_GAP+spread,quad_segs=16))
        region = region.difference(reliefs(items,layer,spread))
        # 形态学开运算去除小尖角和过窄连桥，显式回流始终保留。
        eroded = region.buffer(-WEB/2,quad_segs=10)
        region = eroded.buffer(WEB/2,quad_segs=10).intersection(region).simplify(.003)
        entries = []
        for geom in sorted(polygons(region),key=lambda p:-p.area):
            if geom.area < 1 or geom.intersection(ground).area < .03:
                continue
            poly = orient(geom,-1)
            loops = [encode(ring.coords,FILL_UNIT) for ring in [poly.exterior,*poly.interiors]]
            entries.append(dict(strokeWidth=0,fill=True,path=loops,id=uid(parent+str(len(entries)))))
        if not entries:
            raise ValueError("没有与 GND 相交的地平面")
        head = dict(type="POURED",id=compact(["POURED",parent]))
        data[parent] = (head,dict(pourFill=entries))
    return data


def install_copper(folder: Path):
    """新建板独占调用一次。先插入泪滴再铺铜，并重排文档内的 ticket。"""
    pcb, = (folder/"project").rglob("*.epcb2")
    source = pcb.read_text(encoding="utf-8-sig")
    board = read_board(folder)
    if board.fills or board.teardrops:
        raise ValueError("仅接受未铺铜的新建板")
    items = objects(board)
    board.teardrops = build_teardrops(board,items)
    fills = build_fills(board,items)
    records = "".join(compact(dict(type="TEARDROP",id=ident))+"||"+compact(obj)+"|\n"
                      for ident,obj in board.teardrops.items())
    at = source.index('{"type":"POUR"')
    new = merge_copper(source[:at]+records+source[at:],fills)
    pcb.write_bytes(new.encode("utf8"))


def fill_shapes(board,layer):
    parent, = [k for k,v in board.borders.items() if v["layerId"]==layer]
    for record in board.fills[parent]:
        if not record["fill"] or record["strokeWidth"]!=0:
            raise ValueError("离线地铜不是实心多边形")
        rings = [flatten(path,FILL_UNIT) for path in record["path"]]
        poly = Polygon(rings[0],rings[1:])
        if not poly.is_valid or poly.is_empty or poly.exterior.is_ccw or any(
                not r.is_ccw for r in poly.interiors):
            raise ValueError("地铜轮廓无效或孔洞方向不符")
        yield poly


def audit_copper(board):
    items = objects(board)
    if set(board.fills)!=set(board.borders) or len(board.fills)!=2:
        raise ValueError("双层填充与边界不匹配")
    count = defaultdict(int)
    tight = float("inf")
    seen = set()
    forbidden = Nearby(items,board.teardrops.values())
    for key,row in board.teardrops.items():
        refs = tuple(row["refs"])
        if len(refs)!=2 or refs in seen or not all(r in items for r in refs):
            raise ValueError("泪滴关联图元重复或不存在")
        seen.add(refs)
        (line,trace),(pad,land) = [items[r] for r in refs]
        layer,net = row["layerId"],row["netName"]
        if (line.kind!="track" or pad.kind=="track" or line.layer!=layer or not in_layer(pad,layer)
                or line.net!=net or pad.net!=net):
            raise ValueError("泪滴网络或图层错误")
        p = centre(board,pad.name) if pad.kind=="pad" else pad.a
        g = Polygon(flatten(row["path"]))
        if (p not in (line.a,line.b) or not g.is_valid or g.intersection(trace).area<ANCHOR
                or g.intersection(land).area<ANCHOR or g.difference(trace).difference(land).area<.003):
            raise ValueError("泪滴未跨接焊盘与走线或无有效扩铜")
        tight = min(tight,forbidden.distance(net,layer,g,2.0))
        if min(g.distance(Point(pos)) for pos in board.holes)<4 or not box(
                .5,.5,board.width-.5,board.height-.5).covers(g):
            raise ValueError("泪滴越过机械退让区")
        count[pad.kind]+=1
    expected = build_teardrops(board,items)
    if {tuple(row["refs"]) for row in expected.values()} != seen:
        raise ValueError("泪滴缺失或关联位置不符合规则")
    if not count or tight<CLEAR:
        raise ValueError("无泪滴或泪滴异网间距不足")
    layers = {}
    for parent,row in board.borders.items():
        side = row["layerId"]
        ground,other = layer_objects(board,items,side)
        parts = list(fill_shapes(board,side))
        if not parts or any(p.intersection(ground).area<.025 for p in parts):
            raise ValueError("存在悬浮铜岛或缺少实心铜")
        spread=spread_mm(row)
        centre_lines=union_all(parts)
        copper = centre_lines.buffer(spread,quad_segs=16)
        clearance = copper.distance(other)
        mount = min(copper.distance(Point(p)) for p in board.holes)
        if not outline(row).covers(copper) or clearance<PLANE_MIN or mount<4:
            raise ValueError(f"L{side} 地铜越界或间距不足 {clearance:.4f}")
        if copper.area<board.width*board.height*.45:
            raise ValueError("地铜覆盖异常，检查坐标单位或边界")
        layers["L"+str(side)] = dict(polygons=len(parts),area_mm2=round(copper.area,2),
                percent=round(100*copper.area/(board.width*board.height),2),
                min_gap_mm=round(clearance,4),mount_mm=round(mount,3),isolated=0,
                radial_expansion_mm=spread,minimum_rule_mm=PLANE_MIN,
                boundary_gap_mm=round(centre_lines.distance(other),4))
        if side==2:
            bus = union_all([g for p,g in items.values() if p.kind=="track" and
                             p.net in ("CAN_H","CAN_L")])
            # 通孔自身在地平面上必须留空，单独列出焊盘发射区以外的跨缝面积。
            pads = union_all([g for p,g in items.values() if p.kind=="pad" and
                              p.net in ("CAN_H","CAN_L") and p.layer==12])
            outside = bus.difference(pads.buffer(.6))
            missing = outside.difference(union_all([copper,ground])).area
            layers["L2"]["can_uncovered_mm2"] = round(missing,4)
            if missing > .01:
                raise ValueError("CAN 走线下方地铜不连续，请检查回流路径")
    return dict(teardrops=len(seen), by_target=dict(count), min_drop_gap_mm=round(tight,4),
                layers=layers, source="offline",native_drc=False,
                scope="地铜面积按计入填充精度半径的轮廓并集估算，未扣钻孔，不计单独走线。CAN 检查排除信号通孔焊盘外 0.6 mm 内。")
