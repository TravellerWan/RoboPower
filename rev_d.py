"""Rev D 独立目录工程，电机有硬件开关，5 V 辅源在开关前取电。"""
import argparse
import csv
from pathlib import Path
from native import Project, footprint
from connectors import connector_change_report, connector_plan, write_connector_files
from protection import screen
from installation import installation
from production import build_production_report, write_production_files
from robopower import load, save, validate

ROOT = Path(__file__).resolve().parent
FIXED = ROOT/"examples"
HARNESS = ["VCC", "GND", "CAN_L", "CAN_H"]


def package_for(ref, count, compact=False):
    if compact:
        if ref not in {"J7","J8","J10"} or count != (3 if ref == "J10" else 2):
            raise ValueError("小间距焊盘仅限 J7/J8/J10")
        return footprint(f"XH_250_{count}P_DRAFT", [(2.5*i,0,1.8,1.8,1.0) for i in range(count)])

    def pair(name, pitch, w, h, drill=0):
        return footprint(name, [(x*pitch/2,0,w,h,drill) for x in (-1,1)])

    if ref == "U1":
        pads = [(i*2.54,0,1.8,1.8,1) for i in range(3)]
        pads.extend((dx,-1.1,1.7,3.1,(1,2.4)) for dx in (-3.21,8.29))
        return footprint("SIP3_254",pads,signal_count=3)
    if ref == "U3":
        return footprint("SOT23_6_DBV",[(-s*(i-1)*.95,s*1.2,.62,1.08,0)
                                        for s in (1,-1) for i in range(3)])
    if ref == "JP1":
        return footprint("HDR_254_2P",[(i*2.54,0,1.85,1.85,1.05) for i in range(2)])
    if ref == "U2":
        # 顶视图。1 脚在左下，底排从左向右，顶排从右向左。
        return footprint("MSOP10_050",[(s*(i-2)*.5,-s*2.2,.29,1.05,0)
                                        for s in (1,-1) for i in range(5)])
    if ref in ("Q1","Q2"):
        return footprint("TO220_GDS_CENTRE",[(i*2.54,0,2.12,2.12,1.4) for i in (-1,0,1)])
    if ref in ("D3","D4","D5","D7","D8"):
        # 俯视图双向器件。上排右一左二，公共脚三在下。
        return footprint("SOT23_CAN",[(.95,1.1,.65,1.05,0),(-.95,1.1,.65,1.05,0),(0,-1.1,.65,1.05,0)])
    if ref in ("D1","D2"):
        return pair("SMCJ",7.6,2.5,3.3)
    if ref == "D6":
        return pair("SMB_KA",4.6,2.1,2.6)
    if ref == "C2":
        return pair("RADIAL_5",5,2.3,2.3,1.1)
    if ref in ("C3","C6"):
        return pair("C_1210",3.2,1.4,2.8)
    if ref in ("C4","C10"):
        return pair("C_1206",3,1.4,1.8)
    if ref == "R8":
        return pair("R_2512",5.5,2.05,3.6)
    if ref in ("J1","J9"):
        return pair("DC_WIRE_10",10,6,6,3)
    if ref.startswith("J"):
        return footprint(f"TH_508_{count}P",[(5.08*i,0,2.8,2.8,1.4) for i in range(count)])
    if ref == "F7":
        return pair("AUX_FUSE_EXT",7,3.6,3.6,1.8)
    if ref.startswith("F"):
        return pair("DC_LINK_EXT",10,5,5,3)
    if ref[0] not in ("R","C"):
        raise ValueError("缺少封装 "+ref)
    return pair(ref[0]+"_0805",2,1.1,1.4)


def write_table(path, headings, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(headings)
        w.writerows(rows)


def generate(spec, harness, dest, previous=None, *, variant="D2"):
    if not isinstance(spec,dict) or not isinstance(harness,dict):
        raise ValueError("配置与线束基线须为对象")
    status = validate(spec,harness)
    if spec["pinout"] != HARNESS:
        raise ValueError("Rev D 仅适用于已定义的 +、地、L、H 顺序")
    if "匹配" in status and spec["capacitor"]["rated_v"] != 100:
        raise ValueError("Rev D 的 C1、C8 指定 100 V / 0805")
    plan = connector_plan(spec)
    from connectors import SIGNAL_ROLES, COMPACT_FAMILIES, DEFAULT_CONNECTOR_PLAN
    if variant not in {"D2", "D3"}:
        raise ValueError("未知设计版本")
    compact = set()
    for role, entry in plan["roles"].items():
        if entry["board_family"] == DEFAULT_CONNECTOR_PLAN[role]["board_family"]:
            continue
        if variant != "D3" or entry["board_family"] != COMPACT_FAMILIES.get(role):
            raise ValueError(role + " 板端未定义匹配封装，请从 D3 支持的板座中选择")
        compact.add(SIGNAL_ROLES[role])
    review = screen(spec)
    review["installation"]=installation(spec,review)
    review["connectors"] = plan
    review["open_items"].extend(review["installation"]["warnings"])
    review["open_items"].extend(plan["warnings"])
    n = spec["branches"]
    project = Project("RoboPower_"+str(n))
    note = project.page.annotate
    note(f"ROBOPOWER    /    REV {variant}    /    {n} MOTOR OUTPUTS    +    CAN",35,34,21)
    note(f"7S   3 Ah   10 A PACK     /     {spec['voltage']:g} V   CASE     /     DESIGN REVIEW ONLY",1350,34,16)
    items, rows, interfaces = {}, [], []
    for col, title in enumerate(("INPUT  /  SWITCH", "WINDOW  /  ENABLE", "MOTOR BUS", "HARNESSES",
                                 "STANDBY  /  5 V", "CAN  /  ESD", "SENSE  /  STATUS")):
        note(f"0{col+1}    "+title,30+360*col,93,13)
    def add(col, row, ref, part, labels, nets):
        names, signals = labels.split(), nets.split()
        if ref in compact:
            part += "_XH250"
        project.add(ref,part,names,signals,185+360*col,190+row*127,package_for(ref,len(names), ref in compact))
        items.setdefault(part,[]).append(ref)
        if ref.startswith(("J","F")):
            interfaces.extend([ref,i,label,net] for i,(label,net) in enumerate(zip(names,signals),1))

    add(0,0,"J1","XT60_M_LEAD","+ -","RAW GND")
    add(0,1,"F0","MAIN_DC_EXT","IN OUT","RAW FUSED")
    add(0,2,"D1","TVS_33V_BI","1 2","FUSED GND")
    add(0,3,"C8","100n_100V","1 2","FUSED GND")
    add(0,4,"Q1","CSD19536KCS","G D S","GATE FUSED COMMON_S")
    add(0,5,"Q2","CSD19536KCS","G D S","GATE SENSE_P COMMON_S")
    add(0,6,"R8","8mR_1pct_2W","1 2","SENSE_P VBUS")
    add(0,7,"R1","22k_1pct","1 2","GATE SLEW")
    add(0,8,"C7","47n_100V","1 2","SLEW GND")

    add(1,.45,"U2","LTC4368IMS-2","VIN UV OV RETRY GND SHDN FLT_N VOUT SENSE GATE",
        "FUSED UV OV GND GND ENABLE FAULT_N VBUS SENSE_P GATE")
    add(1,2,"R5","649k_1pct","1 2","FUSED UV")
    add(1,3,"R6","3k_1pct","1 2","UV OV")
    add(1,4,"R7","10k_1pct","1 2","OV GND")
    add(1,5,"R9","47k_1pct","1 2","ENABLE GND")
    add(1,6,"R10","1k_1pct","1 2","EN_IN ENABLE")
    add(1,7,"J10","MOTOR_IO","EN FLT_N RET","EN_IN FAULT_N GND")
    note("J10.1   3V3 active high   /   default OFF",390,1190,11)
    note("J10.2   open drain   /   external pull-up",390,1225,11)

    add(2,0,"D2","SMCJ33A_KA","K A","VBUS GND")
    add(2,1,"C1","100n_100V","1 2","VBUS GND")
    add(2,2,"C2","220u_63V","+ -","VBUS GND")
    add(2,3,"J9","BRAKE_PORT","BUS RET","VBUS GND")
    for i in range(1,n+1):
        rail, ref = f"PWR_{i}",f"J{i+2}"
        add(2,3+i,"F"+str(i),"BRANCH_DC_EXT","IN OUT","VBUS "+rail)
        add(3,(i-1)*1.5,ref,"MOTOR_4P","VCC GND L H",rail+" GND CAN_L CAN_H")
        rows.extend([ref,k,role,net] for k,(role,net) in enumerate(zip(HARNESS,project.pins[ref]),1))
        add(5,i+2,"D"+str((4,5,7,8)[i-1]),"CAN_ESD_36","IO1 IO2 REF","CAN_H CAN_L GND")
    note("J3+   1 PWR    2 GND    3 L    4 H",750,1140,11)
    note(f"Screen {review['motor_screen_a']:g} A total    /    {review['branch_screen_a']:g} A each if equal",750,1170,11)
    note("Battery side. No phase current claim.",750,1200,11)
    note("No long CAN stars. Verify both ends.",750,1230,11)

    add(4,0,"F7","T1.25A_DC_EXT","IN OUT","FUSED AUX_F")
    add(4,1,"D6","B2100_KA","K A","AUX_IN AUX_F")
    add(4,2,"C3","4u7_100V","1 2","AUX_IN GND")
    add(4,3,"C6","4u7_100V","1 2","AUX_IN GND")
    add(4,4,"U1","TSR_1-4850WI","VIN GND VOUT","AUX_IN GND BUCK5")
    add(4,5,"C4","10u_25V","1 2","BUCK5 GND")
    add(4,6,"U3","TPS2553DBVR-1","IN GND EN FLT_N ILIM OUT","BUCK5 GND BUCK5 AUX_FLT ILIM CTRL5")
    add(4,8,"C10","10u_25V","1 2","CTRL5 GND")
    add(3,6,"C9","100n_100V","1 2","BUCK5 GND")
    add(3,7,"R12","33k2_1pct","1 2","ILIM GND")
    add(3,8,"R13","100k_1pct","1 2","BUCK5 AUX_FLT")
    add(4,7,"J8","CTRL_OUT","5V RET","CTRL5 GND")

    add(5,0,"J2","CAN_IN","H L REF","CAN_H CAN_L GND")
    add(5,1,"JP1","END_ONLY","1 2","CAN_H TERM")
    add(5,2,"R2","120R_1pct","1 2","TERM CAN_L")
    add(5,7,"D3","CAN_ESD_36","IO1 IO2 REF","CAN_L CAN_H GND")
    note("JP1 normally open   /   ends only",1830,1190,11)
    note("J8   5 V   /   screen at 0.60 A",1830,1225,11)
    add(6,0,"R3","180k_1pct","1 2","VBUS VSENSE")
    add(6,1,"R4","10k_1pct","1 2","VSENSE GND")
    add(6,2,"C5","10n_50V","1 2","VSENSE GND")
    add(6,3,"R11","1k_1pct","1 2","VSENSE ADC_OUT")
    add(6,4,"J7","ADC_OUT_3V3","ADC REF","ADC_OUT GND")
    for i,label in enumerate(("MONITOR VBUS / 19   (unloaded)", "ADC clamp external. Check power-off.",
                              "J9 needs external dump.", "Interlock required on J10.",
                              "Check F0 / branches / F7 externally.", "Standby live with motors off.",
                              "No hot plug or human testing.")):
        note(label,2190,860+i*49,11)
    note("REVIEW ONLY    /    PACK-SIDE FUSE, PRECHARGE, FAULT LATCH AND ENERGY ABSORPTION MUST BE VERIFIED BEFORE USE",
         35,1310,12)

    report = dict(revision="D",design_variant=variant,review=review,config=spec,harness=harness,
                  candidate=status,bom=items,pins=project.pins,wiring=rows,interfaces=interfaces,
                  connector_plan=plan)
    if variant == "D3":
        report["compact_refs"] = sorted(compact)
        report["review"]["open_items"].extend(
            ref + " 为 2.50 mm 待核封装，无三维模型，需复核实物图纸和插拔方向" for ref in sorted(compact))
    if previous:
        old = load(previous/"design.json")
        report["change"] = dict(from_revision=old.get("revision","legacy"),
            branches=n-old["config"]["branches"],
            quantity={k:len(items.get(k,[]))-len(old["bom"].get(k,[])) for k in sorted(items.keys() | old["bom"].keys())},
            added=[r for r in rows if r not in old["wiring"]],removed=[r for r in old["wiring"] if r not in rows],
            pin_changes={k:{"before":old["pins"].get(k),"after":project.pins.get(k)}
                         for k in sorted(project.pins.keys() | old["pins"].keys())
                         if project.pins.get(k)!=old["pins"].get(k)},
            connector_change=connector_change_report(old.get("connector_plan"),plan))
    dest.mkdir(parents=True,exist_ok=False)
    project.write(dest/"project")
    save(dest/"design.json",report)
    save(dest/"hardware_review.json",review)
    if previous:
        save(dest/"change.json",report["change"])
    write_table(dest/"battery_lead.csv",["电池端","板侧引线","焊线孔","网络","极性"],
                [["XT60-F","XT60-M","J1-1","RAW","正极"],["XT60-F","XT60-M","J1-2","GND","负极"]])
    write_table(dest/"rs02_harness.csv",["板端","孔号","功能","线端外壳","电机脚号","驱动器功能","核实"],
                review["installation"]["motor_harness"])
    for key,content in (("wiring",rows),("interfaces",interfaces)):
        write_table(dest/(key+".csv"),["位号","脚号","功能","网络"],content)
    write_table(dest/"bom.csv",["类型","数量","位号"],[[k,len(v)," ".join(v)] for k,v in items.items()])
    write_connector_files(dest,plan,
                          report.get("change", {}).get("connector_change"))
    production = build_production_report(dest)
    write_production_files(dest, production)
    save(dest/"production_review.json",production)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--harness",type=Path,default=FIXED/"harness.json")
    parser.add_argument("--previous",type=Path)
    parser.add_argument("--branches",type=int)
    args=parser.parse_args()
    try:
        data=load(args.spec)
        if args.branches is not None:
            data["branches"]=args.branches
        result=generate(data,load(args.harness),args.output,args.previous)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    print("Rev D",args.output,len(result["pins"]),"个位号，",len(result["wiring"]),"个电机端子")
    print(result["review"]["motor_state"],"仅评审，电机默认关闭，5 V 可独立带电")


if __name__ == "__main__":
    main()
