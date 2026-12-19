"""对本项目原生导出的 Gerber 及 IPC 做独立栅格连通性复核。需 NumPy 与 OpenCV。"""
import argparse
import collections
from dataclasses import dataclass
import math
from pathlib import Path
import re
import zipfile

import cv2
import numpy as np

from build_review import require, verify_ipc, verify_gerber
from dual_audit import contract_for
from robopower import load, save

BOARD = (120,82)
APERTURE = re.compile(r"%ADD(\d+)([CRO]),([\d.]+)(?:X([\d.]+))?\*%")
DRAW = re.compile(r"G0([123])X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*")
DRILL = re.compile(r"X([\d.]+)Y([\d.]+)(?:G85X([\d.]+)Y([\d.]+))?")
PAD = re.compile(r"^(317|327)(\S+)\s+([A-Z]+\d+)\s*-(\d+)\s+(?:D(\d+))?PA0[01]X\s*(\d+)Y\s*(\d+)X(\d+)Y(\d*)")
# 支持当前版本导出的公制 4.5 位、绝对坐标和圆角。遇到未实现的命令一律停止。


@dataclass(frozen=True)
class Hole:
    x:float
    y:float
    d:float
    slot:float=0

    @property
    def centre(self):
        return round(self.x,4), round(self.y,4)


def drill_table(raw):
    require(b"METRIC,LZ,0000.00000" in raw and b"G90" in raw,"钻孔单位或坐标模式不符")
    sizes={}
    holes=[]
    tool=None
    for row in raw.decode("utf-8-sig").splitlines():
        m=re.fullmatch(r"(T\d+)C([\d.]+)",row)
        if m:
            require(m[1] not in sizes,"钻孔刀具重复")
            sizes[m[1]]=float(m[2])
        elif row.startswith("T"):
            tool=sizes[row]
        elif row.startswith("X"):
            m=DRILL.fullmatch(row)
            require(m is not None and tool,"无法解读钻孔 "+row)
            x,y=map(float,m.groups()[:2])
            end_x,end_y=(float(m[3]),float(m[4])) if m[3] else (x,y)
            require(x==end_x,"仅支持本项目的纵向长槽")
            holes.append(Hole(x,(y+end_y)/2,tool,abs(y-end_y)))
        else:
            require(row.startswith(";") or row in ("","M48","M30","%","G05","G90","METRIC,LZ,0000.00000"),
                    "未知钻孔指令 "+row)
    require(len({h.centre for h in holes})==len(holes),"钻孔重叠或重复")
    return holes


def disk_or_line(array, ppm, start, end, width, color=1, height=None, kind="C"):
    """按像素中心判断图元归属。数组第零行对应板下缘，绘图时再翻转。"""
    a,b=start
    c,d=end
    height=height or width
    assert width>0 and height>0
    if kind=="O":
        if height>width:
            b-=(height-width)/2
            d+=(height-width)/2
        else:
            a-=(width-height)/2
            c+=(width-height)/2
        width=height=min(width,height)
    x0=max(0,int((min(a,c)-width/2)*ppm))
    x1=min(array.shape[1],math.ceil((max(a,c)+width/2)*ppm))
    y0=max(0,int((min(b,d)-height/2)*ppm))
    y1=min(array.shape[0],math.ceil((max(b,d)+height/2)*ppm))
    if kind=="R":
        x0=math.ceil((a-width/2)*ppm-.5)
        x1=math.floor((a+width/2)*ppm-.5)+1
        y0=math.ceil((b-height/2)*ppm-.5)
        y1=math.floor((b+height/2)*ppm-.5)+1
        array[y0:y1,x0:x1]=color
        return
    y,x=np.ogrid[y0:y1,x0:x1]
    x,y=(x+.5)/ppm-a,(y+.5)/ppm-b
    dx,dy=c-a,d-b
    if dx or dy:
        u=np.clip((x*dx+y*dy)/(dx*dx+dy*dy),0,1)
        x,y=x-u*dx,y-u*dy
    array[y0:y1,x0:x1][x*x+y*y<=(width/2)**2+1e-10]=color


def region_mask(target,polygon,ppm):
    # 奇偶扫描线填充。重合的回折路径不应画成横跨隔离带的一条铜线。
    require(len(polygon)>2,"铜区轮廓为空")
    hits=collections.defaultdict(list)
    for (x,y),(u,v) in zip(polygon,polygon[1:]+polygon[:1]):
        if abs(y-v)<1e-10:
            continue
        first=math.ceil(min(y,v)*ppm-.5)
        last=math.ceil(max(y,v)*ppm-.5)
        for i in range(first,last):
            hits[i].append(x+(u-x)*((i+.5)/ppm-y)/(v-y))
    for y,xx in hits.items():
        xx.sort()
        require(len(xx)%2==0 and 0<=y<target.shape[0],"铜区交点错误")
        for x0,x1 in zip(xx[::2],xx[1::2]):
            target[y,math.ceil(x0*ppm-.5-1e-8):math.ceil(x1*ppm-.5-1e-8)]=1


def arc_points(start,end,offset,ccw):
    a,b=start
    xc,yc=a+offset[0],b+offset[1]
    r=math.hypot(*offset)
    require(abs(math.dist(end,(xc,yc))-r)<.001 and r>0,"圆弧坐标不一致")
    angle=math.atan2(b-yc,a-xc)
    sweep=math.atan2(end[1]-yc,end[0]-xc)-angle
    if ccw and sweep<=0:
        sweep+=2*math.pi
    if not ccw and sweep>=0:
        sweep-=2*math.pi
    n=max(1,math.ceil(abs(sweep)/.05))
    return [(xc+r*math.cos(angle+sweep*i/n),yc+r*math.sin(angle+sweep*i/n)) for i in range(1,n)]+[end]


def read_layer(raw,ppm):
    require(b"%FSLAX45Y45*%" in raw and b"%MOMM*%" in raw and raw.rstrip().endswith(b"M02*"),
            "Gerber 不是公制绝对坐标或缺少结束符")
    target=np.zeros((BOARD[1]*ppm,BOARD[0]*ppm),np.uint8)
    defs={}
    polygon=None
    tip=previous=None
    for row in raw.decode("utf-8-sig").splitlines():
        if row.startswith("G04 ") or row in ("","%FSLAX45Y45*%","%MOMM*%","M02*","G75*"):
            continue
        m=APERTURE.fullmatch(row)
        if m:
            defs[int(m[1])]=(m[2],float(m[3]),float(m[4] or m[3]))
            continue
        if row=="G36*":
            require(polygon is None,"铜区嵌套")
            polygon=[]
            continue
        if row=="G37*":
            require(polygon is not None,"铜区缺少起点")
            region_mask(target,polygon,ppm)
            polygon=None
            continue
        if re.fullmatch(r"G54D\d+\*",row):
            tip=defs[int(row[4:-1])]
            continue
        m=DRAW.fullmatch(row)
        require(m is not None,"未知 Gerber 记录 "+row[:80])
        end=(int(m[2])/1e5,int(m[3])/1e5)
        if polygon is not None:
            require(m[6] in ("1","2") and (m[6]=="2")== (not polygon),"铜区轮廓格式变化")
            if m[1]=="1":
                polygon.append(end)
            else:
                polygon.extend(arc_points(previous,end,(int(m[4])/1e5,int(m[5])/1e5),m[1]=="3"))
        elif m[6]!="2":
            require(tip is not None and (m[6]=="3" or tip[0]=="C"),
                    "仅支持圆形走线与圆形、矩形和长圆焊盘")
            kind,w,h=tip
            if m[1]=="1":
                disk_or_line(target,ppm,previous if m[6]=="1" else end,end,w,1,h,kind)
            else:
                require(m[6]=="1" and kind=="C","非圆形圆弧刀具")
                arc=arc_points(previous,end,(int(m[4])/1e5,int(m[5])/1e5),m[1]=="3")
                for u,v in zip([previous]+arc[:-1],arc):
                    disk_or_line(target,ppm,u,v,w)
        previous=end
    require(polygon is None,"Gerber 铜区未闭合")
    return target


def ipc_pins(raw,revision):
    verify_ipc(raw,revision)
    pins={}
    for row in raw.decode("utf-8-sig").splitlines():
        m=PAD.match(row)
        if not m:
            continue
        pin=m[3]+"-"+m[4]
        pins[pin]=(m[2],float(m[6])/1000,float(m[7])/1000,float(m[5] or 0)/1000)
    expected={p:k for k,pp in contract_for(revision).items() for p in pp.split()}
    require({p:v[0] for p,v in pins.items()}==expected,"IPC 引脚坐标不全")
    return pins


class CopperMap:
    def __init__(self, folder, ppm=25):
        require(type(ppm)==int and 12<=ppm<=60,"复核分辨率需在 12 至 60 像素/mm 内")
        self.ppm=ppm
        self.folder=folder
        self.revision=load(folder/"design.json").get("revision","C")
        data=folder/"exports"
        self.pins=ipc_pins((data/"netlist.ipc").read_bytes(),self.revision)
        archive=data/"gerber_review.zip"
        verify_gerber(archive.read_bytes())
        with zipfile.ZipFile(archive) as z:
            self.holes=drill_table(z.read("Drill_PTH_Through.DRL"))
            self.vias=drill_table(z.read("Drill_PTH_Through_Via.DRL"))
            self.mounts=drill_table(z.read("Drill_NPTH_Through.DRL"))
            self.layers=[read_layer(z.read(n),ppm) for n in ("Gerber_TopLayer.GTL","Gerber_BottomLayer.GBL")]
        for rec in self.mounts:
            for layer in self.layers:
                disk_or_line(layer,ppm,rec.centre,rec.centre,rec.d,0)
        self.check_drills()

    def check_drills(self):
        actual={h.centre:h.d for h in self.holes if not h.slot}
        expected={(x,y):d for net,x,y,d in self.pins.values() if d}
        for v in self.vias:
            require(v.centre not in expected,"过孔叠在电气脚上")
            expected[v.centre]=v.d
        require(actual==expected,"金属化钻孔与 IPC 脚位、过孔表不符")
        slots=[h for h in self.holes if h.slot]
        ux,uy=self.pins["U1-1"][1:3]
        require(len(slots)==2 and sorted(h.centre for h in slots)==[(round(ux-3.21,4),round(uy-1.1,4)),
                                                                  (round(ux+8.29,4),round(uy-1.1,4))]
                and all(abs(h.slot-1.4)<1e-5 and h.d==1 for h in slots),"U1 固定槽不匹配")

    def connected(self):
        self.labels=[]
        self.net_ids=[{},{}]
        parent={}
        def root(node):
            while node in parent and parent[node]!=node:
                node=parent[node]
            return node
        def link(a,b):
            x,y=root(a),root(b)
            if x!=y:
                parent[y]=x
        # 孔中心不作导电填充。每个通孔需有完整环形铜，按孔壁把两面联合。
        for i,layer in enumerate(self.layers):
            copy=layer.copy()
            for hole in self.holes:
                disk_or_line(copy,self.ppm,(hole.x,hole.y-hole.slot/2),(hole.x,hole.y+hole.slot/2),hole.d,0)
            count,labels=cv2.connectedComponents(copy,connectivity=4)
            self.labels.append(labels)
        centres={}
        for hole in self.holes:
            ring=[]
            for i,labels in enumerate(self.labels):
                for step in range(32):
                    angle=2*math.pi*step/32
                    offset=hole.d/2+.09
                    x=hole.x+offset*math.cos(angle)
                    y=hole.y+math.copysign(hole.slot/2,math.sin(angle))+offset*math.sin(angle)
                    ring.append((i,int(labels[int(y*self.ppm),int(x*self.ppm)])))
            require(all(v for l,v in ring) and len(set(ring))==2,"孔环断裂或偏移 "+str(hole))
            link(ring[0],ring[-1])
            centres[hole.centre]=ring[0]
        connections=collections.defaultdict(set)
        names={}
        for ref,(net,x,y,d) in self.pins.items():
            node=centres[(x,y)] if d else (0,int(self.labels[0][int(y*self.ppm),int(x*self.ppm)]))
            require(node[1]>0,"焊盘无铜 "+ref)
            group=root(node)
            require(group not in names or names[group]==net,f"Gerber 短接 {ref} {net} / {names.get(group)}")
            names[group]=net
            connections[net].add(group)
        broken=sorted(key for key,labels in connections.items() if len(labels)!=1)
        require(not broken,"Gerber 开路 "+",".join(broken))
        self.drill_names={hole.centre:names.get(root(centres[hole.centre])) for hole in self.holes}
        require(all(self.drill_names[h.centre] for h in self.vias),"发现未连接过孔")
        require(not any(self.drill_names[h.centre] for h in self.holes if h.slot),"U1 固定脚接入电气网络")
        for i,labels in enumerate(self.labels):
            buckets=collections.defaultdict(list)
            for j in range(1,int(labels.max())+1):
                net=names.get(root((i,j)))
                if net:
                    buckets[net].append(j)
            self.net_ids[i]=dict(buckets)
        return dict(pixels_per_mm=self.ppm,nets=len(names),terminals=len(self.pins),
                    plated_drills=len(self.holes),vias=len(self.vias),npth=len(self.mounts),shorts=0,opens=0)

    def mask(self, layer, net):
        return np.isin(self.labels[layer],self.net_ids[layer].get(net,[]))

    def reference(self):
        """统计顶层 CAN 成像面积在底层接地铜上的投影。排除距同网通孔中心 2 mm 以内区域。"""
        gnd=self.mask(1,"GND")
        result={}
        for net in ("CAN_H","CAN_L"):
            area=self.mask(0,net).astype("uint8")
            for key,(name,x,y,d) in self.pins.items():
                if d and name==net:
                    disk_or_line(area,self.ppm,(x,y),(x,y),4,0)
            count=int(area.sum())
            require(count>0,"缺少 CAN 成像")
            gap=int(area[~gnd].sum())
            result[net]=dict(top_area_mm2=round(count/self.ppm**2,4),
                             missing_ground_mm2=round(gap/self.ppm**2,4),
                             over_ground_pct=round(100*(1-gap/count),3))
        return result


def inspect(folder,ppm):
    board=CopperMap(folder,ppm)
    report=board.connected()
    report["can_reference"]=board.reference()
    report["hardware_released"]=False
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--ppm",type=int,default=25)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    result=inspect(args.folder,args.ppm)
    if args.output:
        require(not args.output.exists(),"复核报告已存在")
        save(args.output,result)
    print(result)


if __name__=="__main__":
    main()
