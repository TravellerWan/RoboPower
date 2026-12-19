"""D3K 实际走线复核。只处理明确的直线铜段、焊盘、泪滴和过孔，不以网表相同推断取样质量。"""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import pairwise
import json
import math
from pathlib import Path

from shapely import LineString, Point, Polygon, STRtree, union_all

from copper_d3 import flatten, shape
from pcb_geometry import centre, read_board

SENSE = (("R8-1", "U2-9", "SENSE_P"), ("R8-2", "U2-8", "VBUS"))
MIN_PICKUP_MM = .20


def kelvin_path(board, first, last, net):
    pads = {c.name: c for c in board.pieces if c.kind == "pad"}
    for name in (first, last):
        if name not in pads or pads[name].net != net or pads[name].layer != 1:
            raise ValueError(name + " 缺失、网络或焊盘层错误")
    ends = defaultdict(list)
    others = [p for p in board.pieces if p.net == net and p.layer in (1, 12)]
    for p in others:
        if p.kind == "track" and p.layer == 1 and 0 < 2*p.radius <= .30:
            ends[p.a].append(p)
            ends[p.b].append(p)
    vertices = [centre(board, first)]
    target = centre(board, last)
    chain = []
    while vertices[-1] != target:
        point = vertices[-1]
        edges = [e for e in ends[point] if e not in chain]
        if len(edges) != 1:
            raise ValueError(f"{first} 至 {last} 的顶层取样线缺失或分叉，位置 {point}")
        e = edges[0]
        dest = e.b if e.a == point else e.a
        if dest in vertices:
            raise ValueError(first + " 取样出现回环")
        chain.append(e)
        vertices.append(dest)
    if len(ends[target]) != 1:
        raise ValueError(last + " 引脚存在其他取样分支")
    launch = shape(pads[first])
    # 从取样支线扣去分流焊盘。剩余铜形不应和主干、同网过孔、其他焊盘或泪滴相交。
    pickup = union_all([shape(p) for p in chain]).difference(launch)
    main = []
    direct_power = []
    for p in others:
        if p in chain or p.name in (first, last):
            continue
        body = shape(p)
        main.append(body)
        if p.kind == "track" and p.radius >= .5 and centre(board, first) in (p.a, p.b):
            direct_power.append(p)
    if len(direct_power) != 1:
        raise ValueError(first + " 需要一条独立主功率引线")
    for obj in board.teardrops.values():
        if obj["netName"] == net and obj["layerId"] == 1:
            main.append(Polygon(flatten(obj["path"])))
    if any(side == 1 and name == net for side, name in board.planes):
        raise ValueError("取样同网另有铺铜，需从生产铜形重新核实")
    bulk = union_all(main)
    clearance = pickup.distance(bulk)
    overlap = pickup.intersection(bulk).area
    return dict(start=first, end=last, net=net, points=[list(p) for p in vertices],
                layer=1, widths_mm=sorted({round(p.radius*2, 5) for p in chain}),
                force_width_mm=round(2*direct_power[0].radius, 5),
                length_mm=round(sum(math.dist(a, b) for a, b in pairwise(vertices)), 4),
                outside_pad_gap_mm=round(clearance, 5), shared_area_mm2=round(overlap, 7),
                isolated=clearance >= MIN_PICKUP_MM-1e-5 and overlap < 1e-8)


def kelvin_review(board):
    paths = [kelvin_path(board, *item) for item in SENSE]
    first, second = (row["points"] for row in paths)
    loop = Polygon(first + second[::-1])
    if not loop.is_valid or loop.area <= 0:
        raise ValueError("取样回路交叉或退化")
    # 量到引脚中心的末段共同平行长度。面积用芯片两脚中心、分流两端中心闭合。
    a, b = first[-2:]
    c, d = second[-2:]
    parallel = max(0, min(a[1], c[1])-max(b[1], d[1])) if a[0] == b[0] and c[0] == d[0] else 0
    return dict(paths=paths, area_mm2=round(loop.area, 5), parallel_mm=round(parallel, 4),
                centre_distance_mm=round(abs(d[0]-b[0]), 4) if parallel else None,
                min_gap_target_mm=MIN_PICKUP_MM, independent=all(p["isolated"] for p in paths),
                hardware_verified=False, four_terminal_component=False)


def geometry_notes(board):
    """查找可复现的初级布局问题。焊盘间穿线、线宽和悬线只检查此模板支持的情形。"""
    tracks = [c for c in board.pieces if c.kind == "track"]
    pads = [c for c in board.pieces if c.kind == "pad"]
    vias = [c for c in board.pieces if c.kind == "via"]
    vias_in_pad, wide, stubs, between = [], [], [], []
    shapes = {id(c): shape(c) for c in board.pieces}
    pad_shapes = {p.name: shapes[id(p)] for p in pads}
    tree = STRtree(list(shapes.values()))
    centres = defaultdict(list)
    for p in pads:
        centres[centre(board, p.name)].append(p)
    for v in vias:
        for p in pads:
            if shapes[id(v)].intersects(pad_shapes[p.name]):
                vias_in_pad.append([p.name, list(v.a)])
    for line in tracks:
        dx, dy = (abs(x-y) for x, y in zip(line.a, line.b))
        for pt in (line.a, line.b):
            matches = tree.query(Point(pt), predicate="dwithin", distance=.0001)
            if not any(c is not line and c.net == line.net and c.layer in (line.layer, 12)
                       for c in (board.pieces[j] for j in matches)):
                stubs.append([line.net, line.layer, list(pt)])
            for pad in centres[pt]:
                if pad.net != line.net or pad.layer not in (line.layer, 12) or dx and dy:
                    continue
                w, h = board.pads[pad.name][2:4]
                span = w if not dx else h
                if line.radius*2 > span + .001:
                    wide.append([pad.name, line.net, round(line.radius*2, 4), span])
    axes = [(p, LineString([p.a, p.b])) for p in tracks if p.layer == 1]
    for ref in sorted(board.components):
        if not ref.startswith(("R", "C", "L")):
            continue
        keys = [ref+"-1", ref+"-2"]
        if not all(k in pad_shapes for k in keys):
            continue
        clear = LineString([centre(board, k) for k in keys]).difference(union_all([pad_shapes[k] for k in keys]))
        for piece, axis in axes:
            if clear.intersects(axis):
                between.append([ref, piece.net, list(piece.a), list(piece.b)])
    can = [t for t in tracks if t.net in {"CAN_H", "CAN_L"}]
    return dict(via_in_pad=vias_in_pad, wide_entries=wide, open_ends=stubs, passive_crossings=between,
                min_legend_mm=min(x[3] for x in board.text) if board.text else 0,
                can_layers=sorted({t.layer for t in can}), can_vias=sum(v.net in {"CAN_H", "CAN_L"} for v in vias),
                via_count=len(vias), ground_vias=sum(v.net == "GND" for v in vias))


def review_layout(board):
    report = geometry_notes(board)
    errors = []
    try:
        k = report["kelvin"] = kelvin_review(board)
        if not k["independent"]:
            errors.append("取样线在分流焊盘外与主铜或同网支路相距不足")
        if k["area_mm2"] > 17 or k["parallel_mm"] < 3:
            errors.append("取样回路未达到 D3K 的面积或并行长度目标")
    except ValueError as exc:
        errors.append(str(exc))
    for key, label in (("wide_entries", "轴向入盘线过宽"), ("via_in_pad", "过孔与焊盘相交"),
                       ("open_ends", "导线端点悬空"), ("passive_crossings", "导线穿过阻容焊盘间轴线")):
        if report[key]:
            errors.append(label+" "+str(report[key][:3]))
    if report["can_layers"] != [1] or report["can_vias"]:
        errors.append("CAN 未保持顶层无过孔")
    if report["min_legend_mm"] < 1.14:
        errors.append("丝印字号低于 D3K 目标")
    report.update(errors=errors, passed=not errors, hardware_verified=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    review = review_layout(read_board(args.folder))
    print(json.dumps(review, ensure_ascii=False, indent=2))
    return 0 if review["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
