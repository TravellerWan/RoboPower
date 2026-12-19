"""从成像铜区建立双层方格电阻网络，仅估算给定工况的直流铜损。"""
import argparse
import math
from pathlib import Path
import cv2
import numpy as np
from scipy import sparse
from scipy.sparse import csgraph
from scipy.sparse.linalg import cg, spsolve, LinearOperator
from build_review import require
from fabrication_audit import CopperMap, BOARD
from robopower import save

# 常温退火铜，温度系数按恒质量近似。仅用于比较，不代表工厂叠层。
COPPER_RHO_20 = 1.7241e-8
ALPHA = .00393


def currents(motors=6.0,aux=.5,control=.6):
    require(0 < motors <= 8 and 0 < aux <= .5 and 0 < control <= .6, "超出电源模型边界")
    full=motors+aux
    branch=motors/2
    return {
        "RAW":{"J1-1":full,"F0-1":-full},
        "FUSED":{"F0-2":full,"Q1-2":-motors,"F7-1":-aux},
        "COMMON_S":{"Q1-3":motors,"Q2-3":-motors},
        "SENSE_P":{"Q2-2":motors,"R8-1":-motors},
        "VBUS":{"R8-2":motors,"F1-1":-branch,"F2-1":-branch},
        "PWR_1":{"F1-2":branch,"J3-1":-branch},
        "PWR_2":{"F2-2":branch,"J4-1":-branch},
        "AUX_F":{"F7-2":aux,"D6-2":-aux},
        "AUX_IN":{"D6-1":aux,"U1-1":-aux},
        "BUCK5":{"U1-3":control,"U3-1":-control},
        "CTRL5":{"U3-6":control,"J8-1":-control},
        "GND":{"J1-2":-full,"J3-2":branch,"J4-2":branch,"J8-2":control,"U1-2":aux-control},
    }


def network(squares, vertical, contacts, sources, sheet_ohm):
    """节点电流为正表示注入铜面。取第一个端子为电位参考，保留对独立孤立铜区的检查。"""
    require(abs(sum(sources.values()))<1e-9,"电流不守恒")
    require(contacts.keys()==sources.keys(),"载流端子定义不完整")
    vtx=np.unique(squares[squares>=0])
    n=int(vtx.size)
    require(n>1,"网格太粗或铜区空缺")
    translate=np.full(int(vtx[-1])+1,-1,np.int32)
    translate[vtx]=np.arange(n,dtype=np.int32)
    xs=[]
    ys=[]
    for a,b in ((squares[:,:,:-1],squares[:,:,1:]),(squares[:,:-1,:],squares[:,1:,:])):
        keep=(a>=0)&(b>=0)&(a!=b)
        xs.append(translate[a[keep]])
        ys.append(translate[b[keep]])
    xs.append(translate[np.array([a for a,b,r in vertical],np.int32)])
    ys.append(translate[np.array([b for a,b,r in vertical],np.int32)])
    u,v=np.concatenate(xs),np.concatenate(ys)
    weights=np.ones(len(u))
    if vertical:
        weights[-len(vertical):]=[sheet_ohm/r for a,b,r in vertical]
    edges=sparse.coo_matrix((weights,(u,v)),shape=(n,n)).tocsr()
    edges=edges+edges.transpose()
    _,parts=csgraph.connected_components(edges,directed=False)
    nodes={k:int(translate[t]) for k,t in contacts.items()}
    ref=next(iter(nodes.values()))
    require(min(nodes.values())>=0 and all(parts[node]==parts[ref] for node in nodes.values()),
            "网格中有载流端点被断开，请提升分辨率")
    # 删除不承载电流的浮空片段与零电位参考点。
    selected=parts==parts[ref]
    selected[ref]=False
    lap=csgraph.laplacian(edges).tocsr()
    reduced=lap[selected,:][:,selected]
    injection=np.zeros(n)
    for k,amp in sources.items():
        injection[nodes[k]]+=amp
    b=injection[selected]
    volts=np.zeros(n)
    if len(b)<55000:
        volts[selected]=spsolve(reduced,b)
    else:
        inv_diag=1/reduced.diagonal()
        pre=LinearOperator(reduced.shape,matvec=lambda x:inv_diag*x)
        solution,code=cg(reduced,b,rtol=2e-8,atol=1e-11,maxiter=22000,M=pre)
        require(code==0,"直流网络迭代未收敛 "+str(code))
        volts[selected]=solution
    residual=float(np.max(np.abs(lap@volts-injection)))
    power=float(np.sum(weights*(volts[u]-volts[v])**2)*sheet_ohm)
    require(residual<2e-5 and np.all(np.isfinite(volts)),"电流平衡误差超限")
    require(math.isclose(power,float(injection@volts)*sheet_ohm,rel_tol=1e-5),"铜损与端口功率不一致")
    return dict(nodes=len(b)+1, residual_a=residual, power_w=power,
                mV={k:round(volts[v]*sheet_ohm*1000,6) for k,v in nodes.items()})


def calculate(board,net,sources,ppm,foil_um,barrel_um=20,thickness_mm=1.6,temp=20):
    """圆形通孔每侧内缘作等势电极，孔壁按薄筒。贴片电流端近似为半径 0.45 mm 的接触区。"""
    require(3<=ppm<=board.ppm and 15<=foil_um<=150 and 5<=barrel_um<=100 and -20<=temp<=120,
            "求解参数越界")
    rho=COPPER_RHO_20*(1+ALPHA*(temp-20))
    rsq=rho/(foil_um*1e-6)
    width,height=BOARD[0]*ppm,BOARD[1]*ppm
    active=[]
    for side in (0,1):
        pixels=board.mask(side,net).astype(np.uint8)*255
        active.append(cv2.resize(pixels,(width,height),interpolation=cv2.INTER_AREA)>=128)
    vox=np.stack(active)
    idx=np.full(vox.shape,-1,np.int32)
    idx[vox]=np.arange(np.count_nonzero(vox),dtype=np.int32)
    def electrode(layer,x,y,diameter):
        radius=diameter/2
        extent=radius+max(.5,2/ppm)
        x0,y0=int((x-extent)*ppm),int((y-extent)*ppm)
        view=idx[layer,y0:math.ceil((y+extent)*ppm),x0:math.ceil((x+extent)*ppm)]
        yy,xx=np.ogrid[:view.shape[0],:view.shape[1]]
        radial=np.hypot((xx+x0+.5)/ppm-x,(yy+y0+.5)/ppm-y)
        if diameter:
            zone=(view>=0)&(radial<=radius+1.02/ppm)
        else:
            zone=(view>=0)&(radial<=.45)
        require(zone.any(),f"{net} 找不到接触面 {x},{y}")
        v=int(view[zone].min())
        view[zone]=v
        return v
    links=[]
    metal={}
    for hole in board.holes:
        if board.drill_names[hole.centre]!=net:
            continue
        top,bot=[electrode(l,hole.x,hole.y,hole.d) for l in (0,1)]
        r=rho*thickness_mm*1e-3/(math.pi*(hole.d*1e-3+barrel_um*1e-6)*barrel_um*1e-6)
        links.append((top,bot,r))
        metal[hole.centre]=top
    contacts={}
    for pin in sources:
        actual,x,y,d=board.pins[pin]
        require(actual==net,"载流端子网络不符 "+pin)
        contacts[pin]=metal[(x,y)] if d else electrode(0,x,y,0)
    return network(idx,links,contacts,sources,rsq)


def report_case(board,ppm,foil_um,*,motors=6.0):
    require(board.revision=="D","电源路径仅覆盖双路 Rev D")
    report={}
    for net,sources in currents(motors=motors).items():
        report[net]=calculate(board,net,sources,ppm if net=="GND" else 2*ppm,foil_um)
    def drop(net,a,b):
        data=report[net]["mV"]
        return data[a]-data[b]
    shared=(drop("RAW","J1-1","F0-1")+drop("FUSED","F0-2","Q1-2")
            +drop("COMMON_S","Q1-3","Q2-3")+drop("SENSE_P","Q2-2","R8-1"))
    loss={}
    for i in (1,2):
        motor=shared+drop("VBUS","R8-2",f"F{i}-1")+drop(f"PWR_{i}",f"F{i}-2",f"J{i+2}-1")
        loss[f"motor_{i}_mv"]=round(motor+drop("GND",f"J{i+2}-2","J1-2"),4)
    loss["control_5v_mv"]=round(drop("BUCK5","U1-3","U3-1")+drop("CTRL5","U3-6","J8-1")
                                 +drop("GND","J8-2","U1-2"),4)
    loss["differential_ground_mv"]=round(abs(drop("GND","J3-2","J4-2")),4)
    return dict(motor_total_a=motors,control_output_a=.6,auxiliary_input_a=.5,
                ground_cells_per_mm=ppm,power_cells_per_mm=2*ppm,foil_um=foil_um,
                barrel_um=20,board_thickness_mm=1.6,temperature_c=20,net_results=report,
                copper_mw=round(1000*sum(n["power_w"] for n in report.values()),4),**loss)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("output",type=Path)
    # 高分辨率网格会显著增加稀疏网络构造期间的临时内存占用，默认只跑已验证档。
    parser.add_argument("--mesh",nargs="+",type=int,default=[4])
    parser.add_argument("--foil",nargs="+",type=int,default=[35,70])
    parser.add_argument("--motors",type=float,default=6.0,help="两路合计电流，A，仅用于铜层推算")
    parser.add_argument("--raster",type=int,default=40,choices=(24,32,40),help="导出铜区分辨率，像素/mm")
    args=parser.parse_args()
    require(not args.output.exists(),"请为直流报告选新文件")
    cv2.setNumThreads(1)
    board=CopperMap(args.folder,args.raster)
    connected=board.connected()
    result=dict(hardware_released=False,connected=connected,load_case_a=currents(motors=args.motors),cases=[],
                design_target=dict(motor_total_a=args.motors,motor_branch_a=args.motors/2,
                                   copper_weight_oz=2,
                                   note="板内铜层试算工况，未形成实物额定值"),
                limitations=["仅铜层、孔壁和理想接触模型，未计入电池、线束、保险、接插件、焊点、MOS、采样电阻、U3 和模块压降",
                             f"电机各 {args.motors/2:g} A、辅助输入 0.5 A 和输出 0.6 A 是板内布线试算载荷，未对降压损耗建模",
                             "网格化几何近似，未包含铜厚公差、电热耦合、瞬态、工艺与实物温升。不能据此确认载流额定值"])
    for foil in args.foil:
        for ppm in args.mesh:
            case=report_case(board,ppm,foil,motors=args.motors)
            result["cases"].append(case)
            print(foil,ppm,case["copper_mw"],case["motor_1_mv"],case["motor_2_mv"],
                  case["control_5v_mv"],case["net_results"]["GND"]["nodes"],flush=True)
    save(args.output,result)


if __name__=="__main__":
    main()
