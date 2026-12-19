import argparse
import csv
import json
import math
from pathlib import Path
from native import Project


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


def validate(spec, harness):
    errors = []
    volt, count = spec.get("voltage"), spec.get("branches")
    if type(volt) not in (int,float) or not 18 <= volt <= 30:
        errors.append("输入电压超出模板 18–30 V 或缺失")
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
    if type(rating) not in (int,float) or not math.isfinite(rating) or rating < 1.5*volt or cap["value_nf"]!=100 or cap["package"]!="0805":
        raise ValueError("候选冲突，要求 100 nF、0805、耐压至少为输入的 1.5 倍")
    return "样例参数匹配，采购前复核证据和降额"


def generate(spec, harness, dest, previous=None):
    status = validate(spec,harness)
    n = spec["branches"]
    project = Project("RoboPower_"+str(n))
    note = project.page.annotate
    note(f"ROBOPOWER    /    {n} CHANNELS     +     CAN                               {spec['voltage']} V     /     CONCEPT",30,25,18)
    note("01    SOURCE",30,80,13)
    note("02    BRANCH PROTECTION",380,80,13)
    note("03    MOTOR HARNESS",730,80,13)
    items = {}
    def add(ref,part,labels,nets,x,y):
        project.add(ref,part,labels,nets,x,y)
        items.setdefault(part,[]).append(ref)
    add("J1","DC_IN",["+","-"],["VBUS","GND"],185,165)
    add("J2","CAN_IN",["H","L","REF"],["CAN_H","CAN_L","GND"],185,325)
    add("C1","100n_0805",["1","2"],["VBUS","GND"],185,440)
    rows = []
    for i in range(1,n+1):
        ref, rail, y = f"J{i+2}", f"PWR_{i}", 175+160*(i-1)
        nets = [rail if pin=="VCC" else pin for pin in spec["pinout"]]
        add("F"+str(i),"FUSE_TBD",["IN","OUT"],["VBUS",rail],525,y)
        add(ref,spec["connector"],spec["pinout"],nets,880,y)
        rows.extend([[ref,k,role,net] for k,(role,net) in enumerate(zip(spec["pinout"],nets),1)])
    note("TEST ONLY    /    Verify fuses, return path, CAN termination and harness before use.",30,175+n*160,12)
    report = dict(config=spec,harness=harness,candidate=status,bom=items,pins=project.pins,wiring=rows)
    if previous:
        old = load(previous/"design.json")
        report["change"] = dict(branches=n-old["config"]["branches"],
            quantity={k:len(items.get(k,[]))-len(old["bom"].get(k,[])) for k in sorted(items.keys() | old["bom"].keys())},
            added=[r for r in rows if r not in old["wiring"]],
            removed=[r for r in old["wiring"] if r not in rows])
    dest.mkdir(parents=True,exist_ok=False)
    project.write(dest/"project")
    save(dest/"design.json",report)
    for name,header,content in [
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
        print(args.output, result["candidate"], len(result["wiring"]), "个端子")
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
