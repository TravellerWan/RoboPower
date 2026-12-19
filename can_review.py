"""从原生 PCB 线段重建 CAN 路径，分别报告端子间长度和换层次数。"""
import argparse
from collections import defaultdict
from heapq import heappop, heappush
from itertools import combinations
import json
import math
from pathlib import Path
from robopower import load, save


def point(x,y):
    return round(x*.0254,4),round(y*.0254,4)


def traces(folder):
    file,=(folder/"project").rglob("*.epcb2")
    scope=""
    for row in file.read_text(encoding="utf8").splitlines():
        header,value=map(json.loads,row.removesuffix("|").split("||",1))
        if header["type"]=="DOCHEAD":
            scope=value["docType"]
        if scope=="PCB" and header["type"] in ("LINE","VIA"):
            yield header["type"],value


def shortest(graph,source,target):
    queue=[(0,source)]
    visited=set()
    while queue:
        dist,key=heappop(queue)
        if key in visited:
            continue
        if key==target:
            return round(dist,4)
        visited.add(key)
        for adj,length in graph[key]:
            if adj not in visited:
                heappush(queue,(dist+length,adj))
    raise ValueError(f"未从 PCB 线段找到路径 {source} 到 {target}")


def path_summary(records,net,positions):
    lines=[]
    through=set()
    for kind,rec in records:
        if rec["netName"]!=net:
            continue
        if kind=="VIA":
            through.add(point(rec["centerX"],rec["centerY"]))
        else:
            a,b=point(rec["startX"],rec["startY"]),point(rec["endX"],rec["endY"])
            lines.append((a,b,rec["layerId"],round(rec["width"]*.0254,4)))
    high=net=="CAN_H"
    connectors={}
    for ref in ("J2","J3","J4"):
        offset=(0 if high else 1) if ref=="J2" else (3 if high else 2)
        x,y=positions[ref]
        connectors[ref]=(round(x+offset*5.08,4),y)
    nodes=set(connectors.values())|through
    nodes.update(p for a,b,layer,width in lines for p in (a,b))
    graph=defaultdict(list)
    def edge(a,b,d):
        graph[a].append((b,d))
        graph[b].append((a,d))
    for a,b,layer,width in lines:
        length=math.dist(a,b)
        ordered=sorted((math.dist(a,p),p) for p in nodes
                       if abs(math.dist(a,p)+math.dist(b,p)-length)<.00001)
        for (_,a1),(_,b1) in zip(ordered,ordered[1:]):
            edge((a1,layer),(b1,layer),math.dist(a1,b1))
    # 孔内垂直长度不纳入平面比较。只允许通过同网孔切层。
    for p in through|set(connectors.values()):
        edge((p,1),(p,2),0)
    lengths={f"{a}_{b}":shortest(graph,(connectors[a],1),(connectors[b],1))
             for a,b in combinations(connectors,2)}
    return dict(vias=len(through),width_mm=sorted({w for a,b,l,w in lines}),
                top_mm=round(sum(math.dist(a,b) for a,b,l,w in lines if l==1),4),
                bottom_mm=round(sum(math.dist(a,b) for a,b,l,w in lines if l==2),4),
                port_paths_mm=lengths)


def audit_can(folder):
    data=list(traces(folder))
    positions=load(folder/"positions.json")
    revision=load(folder/"design.json").get("revision","C")
    metrics={net:path_summary(data,net,positions) for net in ("CAN_H","CAN_L")}
    high,low=metrics["CAN_H"],metrics["CAN_L"]
    skew={k:round(abs(v-low["port_paths_mm"][k]),4) for k,v in high["port_paths_mm"].items()}
    if revision=="D" and any(m["vias"] or m["bottom_mm"] or m["width_mm"]!=[.32] for m in (high,low)):
        raise ValueError("Rev D 的 CAN 换层或线宽发生变化")
    return dict(revision=revision,signals=metrics,delta_mm=skew,total_vias=high["vias"]+low["vias"],
                termination="JP1 默认断开，仅在物理末端接入",
                scope="端子间最短平面路径，不包含线束和孔内长度。未做阻抗、时序或实物误码验收",
                hardware_released=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    args=parser.parse_args()
    print(json.dumps(audit_can(args.folder),ensure_ascii=False,indent=2))
