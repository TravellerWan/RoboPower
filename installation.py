"""线束、终端与外接保险筛查。物理端点按实际线束描述，绝不从板上位号推断。"""
import math

from connectors import connector_plan

F407="f407ve_v55"
MOTOR_PINS=("VCC","GND","CAN_L","CAN_H")
# 数据来自对应手册。这里的数据不是压接实物测量结果。
FUSE_SOURCE="https://www.littelfuse.com/assetdocs/littelfuse-datasheet-997-mini58v?assetguid=f4bf5724-5a40-4a44-8f08-c52ae959a5ef"
AUX_SOURCE="https://us.schurter.com/pdf/english/typ_spt_5x20.pdf"
TEMPERATURES=(-40,-20,0,20,40,60,80,100)
CANDIDATES={
    "main":("Littelfuse 0997010.WXN",10,58,1000,7.42,(10,10,9.8,9.2,8.6,8,7.3,6.5),FUSE_SOURCE),
    "motor":("Littelfuse 0997003.WXN",3,58,1000,33.75,(3,2.8,2.7,2.5,2.4,2.2,2,1.8),FUSE_SOURCE),
    "aux":("SCHURTER SPT 0001.2505",1.25,300,1500,None,(),AUX_SOURCE),
}


def validate_number(x, name, low, high):
    if type(x) not in (int,float) or not math.isfinite(x) or not low<=x<=high:
        raise ValueError(f"{name} 需要 {low:g} 到 {high:g} 之间的有限数")
    return x


def optional_bool(data, name):
    value=data.get(name)
    if value is not None and type(value) is not bool:
        raise ValueError(f"{name} 仅接受 true、false 或 null")
    return value


def fuses(spec,install,limits):
    amps=spec.get("loads",{}).get("branch_dc_a")
    fault=spec.get("loads",{}).get("fault_a")
    count=spec["branches"]
    # 无持续负载时只按本版筛查边界演算。给定较小持续值也不能确认峰值可用。
    branch=amps if amps is not None else limits["branch_screen_a"]
    ports={"F0":("main",branch*count+.5),"F7":("aux",.5)}
    ports.update({f"F{k+1}":("motor",branch) for k in range(count)})
    faults=install.get("prospective_a",{})
    if not isinstance(faults,dict) or set(faults)-ports.keys():
        raise ValueError("预期故障电流需按已存在的保险位号填写")
    if fault is not None and "F0" in faults and fault!=faults["F0"]:
        raise ValueError("F0 与 loads.fault_a 不一致")
    ambient=install.get("fuse_ambient_c")
    if ambient is not None:
        validate_number(ambient,"保险环境温度",-40,125)
    report={}
    for ref,(role,current) in ports.items():
        part,rating,vdc,capacity,mohm,curve,url=CANDIDATES[role]
        demand=faults.get(ref,fault if ref=="F0" else None)
        if demand is not None:
            validate_number(demand,ref+" 预期短路电流",.001,1e8)
            if demand>=capacity:
                raise ValueError(f"{ref} 预期故障电流 {demand:g} A 达到或超出候选直流分断值 {capacity} A")
        hot_limit=None
        if curve and ambient is not None and ambient<=100:
            # 用下一档更高温度的表值，禁止拿典型曲线作实物验收。
            idx=next(i for i,t in enumerate(TEMPERATURES) if t>=ambient)
            hot_limit=curve[idx]
            if current>hot_limit:
                raise ValueError(f"{ref} 在 {TEMPERATURES[idx]} °C 典型降额仅 {hot_limit:g} A，"
                                 f"小于筛查负载 {current:g} A")
        if curve and ambient is not None and ambient>100:
            raise ValueError(f"{ref} 缺少该温度下的降额数据")
        report[ref]=dict(candidate=part,nominal_a=rating,rated_vdc=vdc,breaking_a=capacity,
                         fault_case_a=demand,continuous_case_a=current,typical_hot_limit_a=hot_limit,
                         typical_cold_mv=None if mohm is None else round(current*mohm,4),
                         location="外接保险与座",source=url,selection_verified=False)
    return dict(positions=report,ambient_c=ambient,continuous_case_is_assumption=amps is None,
                peak_and_selectivity_verified=False,
                caveats=["F0 只覆盖其下游，J1 前还需靠近电池的线束保护",
                         "电池 10 A 不代表短路电流。支路还可能收到电容和驱动器反馈，须逐位给出故障上界",
                         "按额定电压下分断值初筛，需另核对直流时间常数、最小故障电流和切断时间",
                         "保险座、线规、环境温度、启动 I²t 与上下级选择性待核实。软件拒绝无裕量的输入"])


def installation(spec,limits):
    data=spec.get("installation",{})
    allowed={"controller","usb_vbus","jp1","can_ends","terminations","stubs_m","bus_off_ohm",
             "fuse_ambient_c","prospective_a"}
    if not isinstance(data,dict) or set(data)-allowed:
        raise ValueError("安装参数无效，请核对控制器、CAN 及保险字段")
    controller=data.get("controller","unknown")
    connectors = connector_plan(spec)
    if controller not in (F407,"unknown"):
        raise ValueError("控制板未建模，可使用 unknown 保留人工检查")
    usb=optional_bool(data,"usb_vbus")
    jp1=optional_bool(data,"jp1") if "jp1" in data else False
    if usb:
        raise ValueError("J8 供电时禁止同时接入未隔离的 USB VBUS，保险丝不能防反灌")
    motors=[f"J{i+3}" for i in range(spec["branches"])]
    nodes=["controller","board",*motors]
    ends=data.get("can_ends")
    if ends is not None and (not isinstance(ends,list) or len(ends)!=2 or
                             any(x not in nodes for x in ends) or ends[0]==ends[1]):
        raise ValueError("CAN 干线须填写两个不同的已知物理端点")
    declared=data.get("terminations",{})
    if not isinstance(declared,dict) or set(declared)-({"controller"}|set(motors)):
        raise ValueError("终端位号异常，板上终端请用 jp1 指定")
    terms={k:optional_bool(declared,k) for k in nodes}
    terms["board"]=jp1
    if controller==F407:
        if terms["controller"] is False:
            raise ValueError("F407VE v5.5 原图 R6 已跨接 120 Ω。改装板使用 unknown 并重新测量")
        terms["controller"]=True
    count=sum(v is True for v in terms.values())
    unknown=sum(v is None for v in terms.values())
    if count>2 or count+unknown<2:
        raise ValueError(f"CAN 终端数冲突，已声明 {count} 个，还有 {unknown} 个未知，要求仅两个物理端点各 120 Ω")
    if ends:
        for name,status in terms.items():
            if status is not None and status!=(name in ends):
                raise ValueError(name+" 终端状态与 CAN 物理端点冲突")
    stubs=data.get("stubs_m",{})
    if not isinstance(stubs,dict) or set(stubs)-set(nodes):
        raise ValueError("CAN 支线须按节点提供")
    for name,length in stubs.items():
        validate_number(length,name+" 支线长度",0,100)
        if ends and name in ends and length:
            raise ValueError(name+" 是主干端点，不能另算为非零支线")
        if length>.3:
            raise ValueError(f"{name} 支线 {length:g} m 超出本模板 1 Mbps 的 0.30 m 筛查线")
    measured=data.get("bus_off_ohm")
    if measured is not None:
        validate_number(measured,"断电 H/L 间等效阻值",0,1e6)
        if not 54<=measured<=66:
            raise ValueError("断电 H/L 电阻超出 60 Ω 附近的初筛范围，请核对终端、断线与短接")
    notes=[]
    if not ends or unknown or not all(k in stubs for k in nodes if not ends or k not in ends):
        notes.append("CAN 真实主干端点、终端状态或支线长度存在未知项")
    if measured is None:
        notes.append("断电后测 H/L 等效电阻。两个 120 Ω 并联约 60 Ω，不能凭单次欧姆读数验收")
    if usb is None:
        notes.append("USB VBUS 状态待核实。J8 供电与 USB 供电必须避免互相反灌")
    if controller==F407:
        notes.append("按 F407VE v5.5 图纸，U14-1 为 H、U14-2 为 L，R6 为 120 Ω。另核实共地和 USB F1 回路")
    else:
        notes.append("控制板型号未确认。J2 须接收发器总线侧，J10 引脚逻辑和上电时序另核对")
    harness=[]
    motor_field = connectors["roles"]["motor"]["field_family"]
    for ref in motors:
        for i,net in enumerate(MOTOR_PINS,1):
            harness.append([ref,i,net,motor_field,i,("VBAT+","GND","CAN_L","CAN_H")[i-1],
                            "按 RS02 手册，须断电逐针核实"])
    return dict(controller=controller,usb_vbus=usb,can_ends=ends,terminations=terms,stubs_m=stubs,
                bus_off_ohm=measured,termination_count_known=count,termination_count_unknown=unknown,
                motor_harness=harness,physical_harness_checked=False,controller_verified=False,
                fuses=fuses(spec,data,limits),connector_plan=connectors,warnings=notes)
