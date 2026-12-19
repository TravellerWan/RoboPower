"""按原生 PCB 线段重建同层转角，区分走线拐弯、分支、换层和焊盘落点。"""
from collections import defaultdict
from shapely import LineString
from itertools import combinations
import math

from pcb_geometry import centre, point_seg, EPS


def corner_audit(board):
    rays = defaultdict(set)
    ends = set()
    tracks = defaultdict(list)
    for piece in board.pieces:
        if piece.kind != "track":
            point = centre(board, piece.name) if piece.kind=="pad" else piece.a
            for layer in ((1,2) if piece.layer == 12 else (piece.layer,)):
                ends.add((piece.net, layer, point))
            continue
        tracks[piece.net,piece.layer].append(piece)
        for p,q in ((piece.a,piece.b),(piece.b,piece.a)):
            theta = round(math.degrees(math.atan2(q[1]-p[1],q[0]-p[0])),4) % 360
            rays[piece.net,piece.layer,p].add(theta)
    # 两条线段内部交叉时，交点不是已有端点。补全四条射线再求任意相邻线之间的最小夹角。
    for (net, layer), pieces in tracks.items():
        lines = [LineString([s.a, s.b]) for s in pieces]
        for (a, u), (b, v) in combinations(zip(pieces, lines), 2):
            if not u.crosses(v):
                continue
            intersection = u.intersection(v)
            point = (round(intersection.x, 6), round(intersection.y, 6))
            for s in (a, b):
                theta = round(math.degrees(math.atan2(s.b[1]-s.a[1], s.b[0]-s.a[0])), 4) % 360
                rays[net, layer, point].update((theta, (theta+180) % 360))
    result = dict(bends_45=0, right_or_acute=[], pad_entries=[], junctions=[], acute_branches=[],
                  violations=[], minimum_angle=180, branch_count=0, angled_bends=0)
    for key,angles in rays.items():
        net,layer,p = key
        for line in tracks[net,layer]:
            if p not in (line.a,line.b) and point_seg(p,line.a,line.b)<EPS:
                angle=round(math.degrees(math.atan2(line.b[1]-p[1],line.b[0]-p[0])),4)%360
                angles.update((angle,(angle+180)%360))
        if len(angles)<2:
            continue
        inner=min(min(abs(a-b),360-abs(a-b)) for a,b in combinations(angles,2))
        inner = round(inner, 4)
        result["minimum_angle"] = min(result["minimum_angle"], inner)
        result["branch_count"] += int(len(angles)>2)
        detail=dict(net=net, layer=layer, xy=list(p), angle=inner, legs=len(angles))
        if inner <= 90:
            category = "pad_or_via" if key in ends else "branch" if len(angles)>2 else "corner"
            result["violations"].append(dict(detail, kind=category))
        if len(angles)==2 and 90 < inner < 180 and key not in ends:
            result["angled_bends"] += 1
        if key in ends:
            if inner<=90:
                result["pad_entries"].append(detail)
        elif len(angles)>2:
            result["junctions"].append(detail)
            if inner<90:
                result["acute_branches"].append(detail)
        elif inner<=90:
            result["right_or_acute"].append(detail)
        elif inner == 135:
            result["bends_45"] += 1
    return result
