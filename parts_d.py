"""Rev D 物料证据筛查。只核实可从当前记录证明的字段。"""
import math
import re

# 设计标值、板上封装、容量 nF、额定伏数、介质要求
CAPACITORS = {
    "C1":("100n_100V","C_0805",100,100,"X7R"),
    "C2":("220u_63V","RADIAL_5",220000,63,""),
    "C3":("4u7_100V","C_1210",4700,100,"X7R"),
    "C4":("10u_25V","C_1206",10000,25,"X7R"),
    "C5":("10n_50V","C_0805",10,50,"X7R"),
    "C6":("4u7_100V","C_1210",4700,100,"X7R"),
    "C7":("47n_100V","C_0805",47,100,"X7R"),
    "C9":("100n_100V","C_0805",100,100,"X7R"),
    "C10":("10u_25V","C_1206",10000,25,"X7R"),
    "C8":("100n_100V","C_0805",100,100,"X7R"),
}
RESISTORS = {
    "R1":("22k_1pct",22000),"R2":("120R_1pct",120),"R3":("180k_1pct",180000),
    "R4":("10k_1pct",10000),"R5":("649k_1pct",649000),"R6":("3k_1pct",3000),
    "R7":("10k_1pct",10000),"R8":("8mR_1pct_2W",.008),"R9":("47k_1pct",47000),
    "R12":("33k2_1pct",33200),"R13":("100k_1pct",100000),
    "R10":("1k_1pct",1000),"R11":("1k_1pct",1000),
}
# 精确料号约束可防止把同封装、同系列、不同极性或动作阈值的型号互换。
DIODE_CAN = ("CAN_ESD_36","SOT23_CAN","PESD2CANFD36VT-QR","SOT-23-3","确认箝位与收发器绝对最大值、线电容及焊盘方向")
MOS = ("CSD19536KCS","TO220_GDS_CENTRE","CSD19536KCS","TO-220","G/D/S、漏极散热片绝缘、栅电荷、SOA 与温升待验")
ACTIVE = {
    "U1":("TSR_1-4850WI","SIP3_254","TSR 1-4850WI","PWRM-TH","按厂家资料复核固定脚、5 V 压降、滤波与散热"),
    "U2":("LTC4368IMS-2","MSOP10_050","LTC4368IMS-2#TRPBF","MSOP-10","反向阈值须用 -2 版本，核对负压、恢复和引脚 1"),
    "Q1":MOS,"Q2":MOS,"D3":DIODE_CAN,"D4":DIODE_CAN,"D5":DIODE_CAN,
    "D1":("TVS_33V_BI","SMCJ","SMCJ33CA-13-F","SMC_","双向 TVS。负脉冲仍可能超出 U2 耐受"),
    "D2":("SMCJ33A_KA","SMCJ","SMCJ33A-13-F","SMC_","单向 TVS，K 接母线。禁止作为制动吸收器"),
    "D6":("B2100_KA","SMB_KA","B2100-13-F","SMB_","K 接降压输入，复核反向耐压、热阻和浪涌"),
    "U3":("TPS2553DBVR-1","SOT23_6_DBV","TPS2553DBVR-1","SOT-23-6","高有效锁断版，按 R12 设定。复核启动、压降和故障关断"),
}
PORTS = {"J2":("CAN_IN",3),"J3":("MOTOR_4P",4),"J4":("MOTOR_4P",4),
         "J7":("ADC_OUT_3V3",2),"J8":("CTRL_OUT",2),"J10":("MOTOR_IO",3)}
EXTERNAL = {
    "J1":("XT60_M_LEAD","DC_WIRE_10","电池端母头，板端公头引线。核实极性及上游保险"),
    "J9":("BRAKE_PORT","DC_WIRE_10","须独立核算外接制动吸收器、保护及线束"),
    "F0":("MAIN_DC_EXT","DC_LINK_EXT","总直流保险待定，核实电池端短路分断能力"),
    "F1":("BRANCH_DC_EXT","DC_LINK_EXT","左支路直流保险待定，禁止短接"),
    "F2":("BRANCH_DC_EXT","DC_LINK_EXT","右支路直流保险待定，禁止短接"),
    "F7":("T1.25A_DC_EXT","AUX_FUSE_EXT","外接 1.25 A 慢断候选。核实直流分断与上级配合"),
}


def fields(raw):
    evidence={}
    for entry in re.split("[;；]",raw):
        pair=re.split("[:：]",entry,maxsplit=1)
        if len(pair)==2:
            k,v=map(str.strip,pair)
            if k in evidence and evidence[k]!=v:
                raise ValueError("同一参数有冲突 "+k)
            evidence[k]=v
    return evidence


def value(info,label,units):
    text=info.get(label,"")
    if "" in units and text.isdigit():
        return int(text)
    m=re.fullmatch(r"(?:±\s*)?([0-9]+(?:\.[0-9]+)?)\s*([^\s]+)",text)
    if not m or m[2] not in units:
        raise LookupError("缺少有效参数 "+label)
    num=float(m[1])*units[m[2]]
    if not math.isfinite(num) or num<=0:
        raise ValueError("参数越界 "+label)
    return num


def check(ref, name, package, model):
    if ref in EXTERNAL:
        expected,fp,note=EXTERNAL[ref]
        if name!=expected or package!=fp or model:
            raise ValueError("外接端子与设计不符")
        return "external",note
    if (not model.get("supplier_match",True) or not re.fullmatch(r"C\d+",model.get("Supplier Part",""))
            or not model.get("Manufacturer Part") or not model.get("Manufacturer")):
        raise LookupError("缺少厂商、型号、候选编号或仅为外形参考")
    lib=model.get("library_package") or ""
    if not lib:
        raise LookupError("缺少库封装")
    info=fields(model.get("evidence") or "")
    if ref=="JP1":
        if (name!="END_ONLY" or package!="HDR_254_2P" or model["Manufacturer Part"]!="61300211121"
                or value(info,"间距",{"mm":1})!=2.54 or info.get("插针结构")!="1x2P"):
            raise ValueError("只允许双针 2.54 mm 候选，默认不装插帽")
        return "candidate","2.54 mm 双针，默认不装插帽，配对插帽须另核实"
    if ref in ACTIVE:
        expected,fp,part,series,note=ACTIVE[ref]
        if name!=expected or fp!=package or model["Manufacturer Part"]!=part or not lib.startswith(series):
            raise ValueError("保护、开关或降压器件与指定候选不一致")
        if ref in ("D1","D2"):
            if info.get("极性")!=("双向" if ref=="D1" else "单向"):
                raise ValueError("TVS 极性不符")
            if value(info,"反向工作电压(Vrwm)",{"V":1})!=33 or value(info,"钳位电压",{"V":1})!=53.3:
                raise ValueError("TVS 额定值或规定脉冲下钳位值变化")
        if ref in ("Q1","Q2") and value(info,"漏源电压(Vdss)",{"V":1})<100:
            raise ValueError("MOS 耐压不足")
        return "manual",note
    if ref in PORTS:
        expected,count=PORTS[ref]
        if name!=expected or package!=f"TH_508_{count}P" or "5.08" not in lib:
            raise ValueError("端子脚数或脚距有变")
        if value(info,"间距",{"mm":1})!=5.08 or value(info,"每排PIN数",{"":1})!=count:
            raise ValueError("端子脚数或脚距不匹配")
        if info.get("排数")!="1" or "直插" not in info.get("安装类型",""):
            raise ValueError("需要单排直插端子")
        amps=value(info,"额定电流",{"A":1})
        volts=value(info,"额定电压",{"V":1})
        if amps< (10 if ref in ("J3","J4") else 1) or volts<60:
            raise ValueError("端子额定值低于模板筛查线")
        return "candidate",f"{count}P / 5.08 mm / 库标 {amps:g} A、{volts:g} V，核实进线方向、孔径、端子间隙和降额"
    if ref in CAPACITORS:
        expected,fp,nf,min_v,dielectric=CAPACITORS[ref]
        if name!=expected or package!=fp:
            raise ValueError("设计标值或电容封装发生变化")
        if ref=="C2":
            if "BD10.0-P5.00" not in lib:
                raise ValueError("径向电容外径或脚距不符")
        elif lib!="C"+fp[-4:]:
            raise ValueError("电容封装不匹配")
        actual=value(info,"容值",{"pF":.001,"nF":1,"uF":1000,"µF":1000,"μF":1000})
        volts=value(info,"额定电压",{"V":1})
        if actual!=nf or volts<min_v:
            raise ValueError(f"要求 {nf:g} nF、耐压至少 {min_v} V")
        if dielectric and not info.get("温度系数"):
            raise LookupError("介质信息缺失")
        if dielectric and dielectric!=info["温度系数"]:
            raise ValueError("指定介质为 "+dielectric)
        if value(info,"精度",{"%":1})>(20 if ref=="C2" else 10):
            raise ValueError("电容公差不匹配")
        return "candidate",f"{actual:g} nF / {volts:g} V / {lib}，复核偏压、纹波、温升及机械空间"
    if ref in RESISTORS:
        expected,ohms=RESISTORS[ref]
        fp="R_2512" if ref=="R8" else "R_0805"
        if name!=expected or package!=fp or lib!=fp.replace("_",""):
            raise ValueError("阻值标记或电阻封装不符")
        actual=value(info,"阻值",{"mΩ":.001,"Ω":1,"kΩ":1000,"MΩ":1e6})
        tolerance=value(info,"精度",{"%":1})
        watts=value(info,"功率",{"W":1,"mW":.001})
        if not math.isclose(actual,ohms,rel_tol=1e-9) or tolerance>1 or watts<(2 if ref=="R8" else .125):
            raise ValueError(f"要求 {ohms:g} Ω、1% 以内，复核功率")
        return "candidate",f"{actual:g} Ω / {tolerance:g}% / {watts:g} W，功耗、温漂及引线误差待核实"
    raise ValueError("Rev D 出现未知位号 "+ref)


def review(ref, name, package, model):
    try:
        return check(ref,name,package,model)
    except LookupError as e:
        return "unverified",str(e)
    except ValueError as e:
        return "conflict",str(e)
