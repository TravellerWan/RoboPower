"""按原生 PCB 线段重建同层转角，区分走线拐弯、分支、换层和焊盘落点。"""
from collections import defaultdict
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
    result = dict(bends_45=0, right_or_acute=[], pad_entries=[], junctions=[], acute_branches=[])
    for key,angles in rays.items():
        net,layer,p = key
        for line in tracks[net,layer]:
            if p not in (line.a,line.b) and point_seg(p,line.a,line.b)<EPS:
                angle=round(math.degrees(math.atan2(line.b[1]-p[1],line.b[0]-p[0])),4)%360
                angles.update((angle,(angle+180)%360))
        if len(angles)<2:
            continue
        inner=min(min(abs(a-b),360-abs(a-b)) for a,b in combinations(angles,2))
        detail=dict(net=net, layer=layer, xy=list(p), angle=inner, legs=len(angles))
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
