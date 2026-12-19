import argparse
import csv
import json
import math
from pathlib import Path
from power import add_power, requirements
from native import Project, footprint


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


def validate(spec, harness):
    errors = []
    volt, count = spec.get("voltage"), spec.get("branches")
    if type(volt) not in (int,float) or not 20 <= volt <= 29.4:
        errors.append("输入电压超出模板 20–29.4 V 或缺失")
    if type(count) is not int or count not in (2,4):
        errors.append("支路数必须是 2 或 4")
    connector = spec.get("connector")
    pins = spec.get("pinout")
    if connector != "MOTOR_4P" or not isinstance(pins,list) or len(pins)!=4:
        errors.append("需指定 MOTOR_4P 和四个脚位")
    else:
        expected = harness.get(connector)
        if not isinstance(expected,list) or sorted(map(str,expected)) != ["CAN_H","CAN_L","GND","VCC"]:
            errors.append("线束基线不完整")
        else:
            for i,(actual,wanted) in enumerate(zip(pins,expected),1):
                if wanted != actual:
                    errors.append(f"{connector} 脚 {i} 预期 {wanted}，实际 {actual}")
    if errors:
        raise ValueError(" / ".join(errors))
    cap = spec.get("capacitor")
    if not isinstance(cap,dict) or not all(cap.get(k) for k in ("value_nf","rated_v","package","evidence")):
        return "待核实，缺少容量、耐压、封装或证据"
    rating = cap["rated_v"]
    if type(rating) not in (int,float) or not math.isfinite(rating) or rating < max(63,1.5*volt) or cap["value_nf"]!=100 or cap["package"]!="0805":
        raise ValueError("候选冲突，要求 100 nF、0805、耐压至少 63 V")
    return "样例参数匹配，采购前复核证据和降额"


def generate(spec, harness, dest, previous=None):
    status = validate(spec,harness)
    review = requirements(spec)
    n = spec["branches"]
    project = Project("RoboPower_"+str(n))
    note = project.page.annotate
    note(f"ROBOPOWER     /     {n} BRANCHES     +     CAN                 {spec['voltage']} V   DC",30,28,21)
    note("7S     /     DUAL POWER AND CONTROL     /     EVALUATION" if n == 2 else
         "7S     /     QUAD POWER AND CONTROL     /     EVALUATION",1120,28,16)
    budget = review["current_budget"]
    pack = budget["battery"]
    note(f"01    INPUT   /   {pack['series']}S   {pack['capacity_ah']} Ah   {pack['budget_a']} A TOTAL",30,80,13)
    note("XT60-F pack    /    XT60-M lead    /    J1.1 +    J1.2 -",30,222,10)
    note("BATTERY-SIDE BUDGET   /   NOT A CURRENT LIMIT",30,880,12)
    note(f"Motors {budget['motor_budget_a']:g} A total     /     {budget['per_branch_budget_a']:g} A per branch if equal",30,917,12)
    note(f"5 V supply input reserve {budget['aux_input_reserve_a']:g} A     /     Headroom {budget['headroom_a']:g} A",30,954,12)
    note("03    BRANCH FUSES",735,80,13)
    note("04    MOTOR HARNESS",1095,80,13)
    items = {}
    def add(ref,part,labels,nets,x,y):
        if ref=="U1":
            # 参考直插版底视图，外壳固定脚为无网络长圆槽。
            pads=[(i*2.54,0,1.8,1.8,1) for i in range(3)]
            pads.extend((dx,-1.1,1.7,3.1,(1,2.4)) for dx in (-3.21,8.29))
            package=footprint("SIP3_254",pads,signal_count=3)
        elif ref=="Q1":
            package=footprint("TO220_GDS",[(i*2.54,0,2.1,2.1,1.3) for i in range(3)])
        elif ref=="D3":
            package=footprint("SOT23_ESD",[(-1.1,.95,1,.6,0),(-1.1,-.95,1,.6,0),(1.1,0,1,.6,0)])
        elif ref=="D2":
            package=footprint("SMCJ",[(i*3.8,0,2.5,3.3,0) for i in (-1,1)])
        elif ref=="C2":
            package=footprint("RADIAL_5",[(i*2.5,0,2,2,1) for i in (-1,1)])
        elif ref in ("F0","F1","F2","F3","F4"):
            package=footprint("DC_LINK_EXT",[(i*5,0,5,5,3) for i in (-1,1)])
        elif ref == "D1":
            package=footprint("SOD123_D1",[(i*1.5,0,1.4,1.8,0) for i in (-1,1)])
        elif ref in ("C3","C4","R1"):
            package=footprint("SMD_1206",[(i*1.5,0,1.4,1.8,0) for i in (-1,1)])
        elif ref in ("J1","J9"):
            package=footprint("DC_WIRE_10",[(i*5,0,6,6,3) for i in (-1,1)])
        elif ref.startswith("J"):
            package = footprint(f"TH_508_{len(nets)}P",
                                [(5.08*i,0,2.8,2.8,1.4) for i in range(len(nets))])
        elif ref.startswith("F"):
            package = footprint("F_1206",[(i*1.5,0,1.4,1.8,0) for i in (-1,1)])
        else:
            package = footprint("R_0805" if ref.startswith("R") else "C_0805",[(i,0,1.1,1.4,0) for i in (-1,1)])
        if ref in ("F1","F2","F3","F4","J3","J4","J5","J6"):
            x = 880 if ref.startswith("F") else 1240
        project.add(ref,part,labels,nets,x,y,package)
        items.setdefault(part,[]).append(ref)
    add("J1","XT60_M_LEAD",["+","-"],["RAW","GND"],185,165)
    add("J2","CAN_IN",["H","L","REF"],["CAN_H","CAN_L","GND"],185,325)
    add("C1","100n_0805",["1","2"],["VBUS","GND"],185,440)
    add_power(add,note)
    rows = []
    for i in range(1,n+1):
        ref, rail, y = f"J{i+2}", f"PWR_{i}", 175+160*(i-1)
        nets = [rail if pin=="VCC" else pin for pin in spec["pinout"]]
        add("F"+str(i),"FUSE_TBD",["IN","OUT"],["VBUS",rail],525,y)
        add(ref,spec["connector"],spec["pinout"],nets,880,y)
        rows.extend([[ref,k,role,net] for k,(role,net) in enumerate(zip(spec["pinout"],nets),1)])
    note("WIRING   /   SIGNAL     J2       MOTOR",748,834,13)
    note("CAN_H                    1               4",748,868,12)
    note("CAN_L                    2               3",748,901,12)
    note("GND                       3               2",748,934,12)
    note("J8     5 V  /  GND     .     CONTROL ONLY",1100,834,13)
    note("J7     SENSE  /  GND     .     VBUS / 19",1100,871,12)
    note("J9     VBUS  /  GND      .     EXTERNAL BRAKE",1100,905,12)
    note("EVALUATION ONLY    /    CHECK FUSE RATINGS, POLARITY, BREAKING CAPACITY AND REGENERATION BEFORE USE",30,1050,12)
    report = dict(review=review,config=spec,harness=harness,candidate=status,bom=items,pins=project.pins,wiring=rows)
    if previous:
        old = load(previous/"design.json")
        report["change"] = dict(branches=n-old["config"]["branches"],
            quantity={k:len(items.get(k,[]))-len(old["bom"].get(k,[])) for k in sorted(items.keys() | old["bom"].keys())},
            added=[r for r in rows if r not in old["wiring"]],
            removed=[r for r in old["wiring"] if r not in rows])
    dest.mkdir(parents=True,exist_ok=False)
    project.write(dest/"project")
    save(dest/"design.json",report)
    save(dest/"hardware_review.json",review)
    if previous:
        save(dest/"change.json", report["change"])
    for name,header,content in [
        ("battery_lead",["电池端","板侧引线","焊线孔","网络","极性"],
         [[pack["connector"],budget["input_lead"],"J1-1","RAW","正极"],
          [pack["connector"],budget["input_lead"],"J1-2","GND","负极"]]),
        ("wiring",["位号","脚号","功能","网络"],rows),
        ("bom",["类型","数量","位号"],[[k,len(v)," ".join(v)] for k,v in items.items()])]:
        with (dest/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(content)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("spec",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--harness",type=Path,default=Path(__file__).parent/"examples/harness.json")
    parser.add_argument("--previous",type=Path)
    parser.add_argument("--branches",type=int)
    args = parser.parse_args()
    data = load(args.spec)
    if args.branches is not None:
        data["branches"] = args.branches
    try:
        result = generate(data,load(args.harness),args.output,args.previous)
        budget = result["review"]["current_budget"]
        print(f"电机预算合计 {budget['motor_budget_a']:g} A，均分每路 {budget['per_branch_budget_a']:g} A，"
              "仅配置检查，实际载流与限流未验证")
        print(args.output, result["candidate"], len(result["wiring"]), "个端子")
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
