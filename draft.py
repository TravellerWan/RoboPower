"""离线生成独立的 D3 目录工程或通用接线规划。全程不调用图形编辑器。"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import board_d3
from board_review import make_board
from board_view import svg, TITLES
from connectors import COMPACT_FAMILIES, SIGNAL_ROLES, connector_plan, DEFAULT_CONNECTOR_PLAN, validate_family
from mechanical import screens
from layout_audit import review_layout
from pcb_geometry import audit, read_board
from routing_rules import corner_audit
from copper_d3 import install_copper, audit_copper
from production import build_production_report, write_production_files
from rev_d import FIXED, ROOT, generate, package_for, write_table
from parts_d import review as review_part
from robopower import load, save

DEFAULT = FIXED / "rev_d.json"
CACHE = ROOT / ".cache"
DRAFT_NOTE = "D3K2 离线版已生成泪滴和双层地铜。换版后需在嘉立创重铺铜并运行 DRC，未实测。"
MOTOR_PLUGS = {"AMASS_XT30_2P2_FIELD": "艾迈斯 XT30 (2+2)", "KF128_4P_5.08_BOARD": "5.08 mm 四位端子"}


def compact_parts(spec):
    plan = connector_plan(spec)["roles"]
    return [ref for role,ref in SIGNAL_ROLES.items() if plan[role]["board_family"] == COMPACT_FAMILIES[role]]


SIGNAL_HINTS = {
    "CAN": "H/L 双绞，核实参考地和两端终端",
    "RS-485": "核对 A/B 定义、参考地和两端终端",
    "UART": "核实电平、共地及 TX/RX 交叉",
    "POWER": "只供电，核实极性、保险、线规和锁止",
}


def validate_custom(raw):
    """通用规划模式不使用固定 7S 保护门限或 RS02 的脚号映射。"""
    if not isinstance(raw,dict) or raw.get("mode")!="plan":
        raise ValueError("通用规划需要 mode=plan")
    fields = {"voltage":(1,100), "supply_a":(.1,200), "reserve_a":(0,200),
              "branches":(1,8), "branch_dc_a":(0,200)}
    if set(raw) - (set(fields) | {"mode","labels","channels"}):
        raise ValueError("通用规划中含有未识别的参数")
    for key,(lo,hi) in fields.items():
        if type(raw.get(key)) not in (float,int) or not lo <= raw[key] <= hi:
            raise ValueError(f"{key} 请填写 {lo:g} 至 {hi:g} 之间的数值")
    if type(raw["branches"]) is not int:
        raise ValueError("电机路数应为整数")
    if raw["reserve_a"] >= raw["supply_a"]:
        raise ValueError("预留电流应小于电源总预算")
    labels = raw.get("labels",[])
    if not isinstance(labels,list) or len(labels) not in (0,raw["branches"]):
        raise ValueError("请为每路电机各填一个名称，或全部留空")
    for name in labels:
        if (not isinstance(name,str) or not 1 <= len(name) <= 24 or not name[0].isalnum()
                or any(c in name for c in "\r\n\t\x00")):
            raise ValueError("支路名称请以汉字、数字或字母开头，长度 1 至 24 个字符")
    if len(set(labels)) != len(labels):
        raise ValueError("支路名称重复")
    count = raw["branches"]
    available = raw["supply_a"] - raw["reserve_a"]
    channels=raw.get("channels",[{"current_a":raw["branch_dc_a"],"signal":"CAN"} for _ in range(count)])
    if not isinstance(channels,list) or len(channels)!=count:
        raise ValueError("分路明细必须与支路数量相同")
    for i,channel in enumerate(channels,1):
        if (not isinstance(channel,dict) or set(channel)!={"signal","current_a"}
                or type(channel["current_a"]) not in (int,float) or not 0<=channel["current_a"]<=200
                or not isinstance(channel["signal"],str) or channel["signal"] not in SIGNAL_HINTS):
            raise ValueError(f"第 {i} 路请核实需求电流和信号类型")
    requested = math.fsum(channel["current_a"] for channel in channels)
    return dict(kind="plan",mode="plan", config=raw, available_a=round(available,6),
                equal_share_a=round(available/count,6), requested_a=round(requested,6),
                over=round(requested-available,6)>0, channels=channels,
                excess_a=round(max(0,requested-available),6),
                branches=labels or [f"电机 {i+1}" for i in range(count)],
                status="仅作电源预算和线束规划，未匹配板卡、封装、保护或电机脚序。",
                native_drc=False,hardware_released=False)


def file_hashes(folder):
    return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and p!=folder/"draft_manifest.json"}


def check_draft(folder):
    record = load(folder/"draft_manifest.json")
    if (record.get("native_drc") is not False or record.get("hardware_released") is not False
            or record.get("files") != file_hashes(folder)):
        raise ValueError("文件清单或复核标记与生成时不符")
    if record["kind"]=="pcb":
        report = review_geometry(folder)
        if (folder/"layout_check.json").exists():
            layout = review_layout(read_board(folder))
            if not layout["passed"] or layout != load(folder/"layout_check.json"):
                raise ValueError("布线复查与初次记录不一致")
        if report != load(folder/"geometry.json"):
            raise ValueError("几何复查与初次记录不一致")
    return record


def review_geometry(folder):
    report = audit(folder)
    board = read_board(folder)
    report["assembly"] = screens(board)
    report["copper"] = audit_copper(board)
    angles = report["corners"] = corner_audit(board)
    if angles["violations"]:
        report["errors"].append("同层走线存在直角或锐角，含焊盘、过孔、分支与交点 " + str(angles["violations"][:4]))
    report["errors"].extend(report["assembly"]["errors"])
    if max(report["can"]["delta_mm"].values()) > .25:
        report["errors"].append("CAN 端子路径差大于 D3 的 0.25 mm 设计目标")
    report["passed"] = not report["errors"]
    if not report["passed"]:
        raise ValueError("几何检查未通过，" + "，".join(report["errors"][:4]))
    return report


def schematic_candidates(design, report):
    """四路原理图没有板图模型。按独立设计值核实候选，再补入分单，不写入三维模型。"""
    library = load(FIXED / "rev_d_models.json")
    repeat = {"J5": "J3", "J6": "J4", "D7": "D4", "D8": "D5"}
    for row in report["rows"]:
        ref = row["ref"]
        target = repeat.get(ref, ref)
        if ref in design["compact_refs"] or row["method"] == "external_harness":
            continue
        model = library.get(target, {})
        fp = package_for(ref, len(design["pins"][ref])).title
        status, note = review_part(target, row["item"], fp, model)
        if status not in {"candidate", "manual"}:
            row["risks"].append("未采用候选，" + note)
            continue
        row.update(package=model["library_package"], supplier_part=model["Supplier Part"],
                   manufacturer_part=model["Manufacturer Part"], evidence_ref=target)
        row["risks"].append("原理图选料参考，未验证四路 PCB")
    report["warnings"].append("四路只有原理图，候选按同功能器件核对，不作为已完成 PCB 的贴片单")


def write_wiring(folder, design):
    """D3 工程用一份接线表覆盖电机、控制口及外部保险，保留原来的电机网络和功能列。"""
    roles = {"J1": "battery", "J2": "can_in", "J9": "brake",
             **{ref: role for role, ref in SIGNAL_ROLES.items()},
             **{f"J{i}": "motor" for i in range(3, 7)}}
    motors = {row[0] for row in design["wiring"]}
    all_pins = design["wiring"] + [row for row in design["interfaces"] if row[0] not in motors]
    rows = []
    for ref, number, label, net in all_pins:
        if ref in roles:
            pair = design["connector_plan"]["roles"][roles[ref]]
            connection = " → ".join(validate_family(pair[side + "_family"], roles[ref], side)["title"]
                                    for side in ("board", "field"))
        elif ref == "JP1":
            connection = "只在总线端点接入 120 Ω，默认断开"
        else:
            connection = "外接直流保险，须验证分断能力"
        rows.append([ref, number, label, net, connection])
    write_table(folder / "wiring.csv", ["位号", "脚号", "功能", "网络", "线束要求"], rows)


def draft_files(folder: Path, spec: dict):
    if not isinstance(spec,dict):
        raise ValueError("请导入参数 JSON 对象")
    if spec.get("mode") == "plan":
        view = validate_custom(spec)
        folder.mkdir(parents=True, exist_ok=False)
        save(folder/"plan.json",view)
        rows = [[label,spec["voltage"],line["current_a"],view["equal_share_a"],line["signal"],
                 view["requested_a"],view["available_a"],view["excess_a"],SIGNAL_HINTS[line["signal"]]]
                for label,line in zip(view["branches"],view["channels"])]
        write_table(folder/"wiring_plan.csv",["支路","输入 V","每路需求 A","等分预算 A","信号",
                    "合计需求 A","可用 A","超额 A","待核实"],rows)
        kind, note = "plan",view["status"]
    else:
        if spec.get("mode") is not None:
            raise ValueError("未识别的方案类型")
        design = generate(spec,load(FIXED/"harness.json"),folder,variant="D3")
        write_wiring(folder, design)
        compact = design["compact_refs"]
        dual = spec["branches"]==2
        kind = "pcb" if dual else "schematic"
        if dual:
            models = {k:v for k,v in load(FIXED/"rev_d_models.json").items() if k not in compact}
            make_board(folder,load(FIXED/"board_stack.json"),models,True,board_d3.layout_for(compact))
            install_copper(folder)
            save(folder/"layout_review.json",dict(board_d3.LAYOUT_PROFILE, compact_refs=compact,
                                                native_drc=False, ground_fill_rebuilt=False, ground_fill="offline"))
            report = review_geometry(folder)
            save(folder/"geometry.json",report)
            board=read_board(folder)
            practice = review_layout(board)
            if not practice["passed"]:
                raise ValueError("布线复核未通过，" + "，".join(practice["errors"]))
            save(folder/"layout_check.json", practice)
            for file,mode in (("board","assembly"),("top","top"),("bottom","bottom")):
                (folder/(file+".svg")).write_text(svg(board,mode=mode),encoding="utf-8")
        report = build_production_report(folder)
        if not dual:
            schematic_candidates(design, report)
        for row in report["rows"]:
            if row["ref"] in compact:
                row.update(package="XH 2.50 mm 待核",supplier_part="",manufacturer_part="")
                row["risks"].append("未绑定模型，须核实封装与装配尺寸")
        write_production_files(folder,report)
        note = DRAFT_NOTE if dual else "四路仅生成原理图、接线表和装配清单。没有四路 PCB。"
        view = dict(kind=kind, config=spec, review=design["review"], pins=design["pins"],
                    rows=report["rows"], assembly={k:len(report[k+"_refs"]) for k in ("smt","hand","external")},
                    compact=compact, status=note)
        if dual:
            view["layout_check"]=practice
            view["geometry"]=load(folder/"geometry.json")
            view["svg"]=(folder/"board.svg").read_text(encoding="utf-8")
        (folder/"READ_ME.md").write_text(
            "# RoboPower 机器人分电板 · D3\n\n"+note+"\n\n"
            "请在嘉立创 EDA 专业版中打开 project 下的 .eprj3，保持整个目录结构。"
            "实际载流、故障分断、回馈、温升和整机联锁均未实测，勿直接下单或带载。\n\n"
            "线束见 wiring.csv。贴片、手焊和外部件分别见 smt_bom.csv、hand_assembly.csv 和 external_harness.csv。\n",
            encoding="utf8")
    save(folder/"design_spec.json",spec)
    save(folder/"draft_manifest.json",dict(kind=kind, files=file_hashes(folder), native_drc=False,
                                          hardware_released=False, note=note))
    return view


def create_draft(destination, spec):
    """在缓存副本内完成审查，目标目录始终采用独占新建。"""
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"请指定不存在的新目录 {destination.name}")
    CACHE.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=CACHE) as scratch:
        folder = Path(scratch)/"draft"
        view = draft_files(folder,deepcopy(spec))
        check_draft(folder)
        shutil.copytree(folder,destination)
        if file_hashes(destination) != load(destination/"draft_manifest.json")["files"]:
            raise ValueError("复制后校验不一致")
    return view


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--spec",type=Path,default=DEFAULT)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if args.check:
        record=check_draft(args.folder)
        print("离线文件复核完成",record["note"])
    else:
        projection = create_draft(args.folder,load(args.spec))
        print(args.folder,projection["status"])


if __name__=="__main__":
    main()
