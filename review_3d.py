"""双路 PCB 装配评审版的生成和原生复检。"""
import argparse
from eda_session import call, review_copy
from pathlib import Path
from dual_audit import audit_pair
from board_review import make_board
from robopower import load, save, generate
from verify import ROOT, expected, parse_net


def validate_board(folder):
    target = folder / "project"
    links = load(folder / "models.json")
    pins = load(folder / "design.json")["pins"]
    with review_copy(target) as (sid, audit, version):
        data = call("invoke", "--session", sid, "--code-file", ROOT/"check_board.js", "--timeout", 70000)
    check_readback(folder, data, pins, links, audit, version)


def check_readback(folder, data, pins, links, audit, version):
    data["version"] = version
    revision = load(folder/"design.json").get("revision","C")
    audit_result = audit_pair(data["sch_net"],data["pcb_net"],revision)
    data["independent_wiring"] = audit_result
    for kind in ("sch_net","pcb_net"):
        net = data.pop(kind)
        (folder/(kind+".net")).write_text(net,encoding="utf8")
        data[kind+"_match"] = parse_net(net) == expected(pins)
    data["files"] = audit
    data["missing"] = [ref for ref,m in links.items()
                       if (data["models"].get(ref) or {}).get("uuid") != m["3D Model"].split("|")[0]]
    save(folder/"checks.json",data)
    copper = data["copper"]
    if copper["ratlines"] or copper["more"]:
        raise ValueError("存在未完成的飞线")
    if ((folder/"copper.json").exists() or copper["boundaries"]) and (copper["boundaries"],copper["fills"])!=(2,2):
        raise ValueError("未从保存的工程读回完整覆铜")
    checks = data["pcb_drc"]
    if (not audit_result["passed"] or data["missing"] or data["sch_drc"]!=[] or checks["state"]!="passed" or
            checks["totalCount"] or checks["failedItems"] or not data["sch_net_match"] or
            not data["pcb_net_match"] or len(data["models"])!=len(pins)):
        raise ValueError("模型、网表或 DRC 未通过，见 checks.json")
    print("独立接线约束、模型关联、双网表、原理图和 PCB 检查通过",len(links),"个模型")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--check-only",action="store_true")
    args = parser.parse_args()
    if not args.check_only:
        source=ROOT/"examples"
        generate(load(source/"dual.json"),load(source/"harness.json"),args.folder)
        make_board(args.folder,load(source/"board_stack.json"),load(source/"dual_models.json"))
    validate_board(args.folder.resolve())


if __name__ == "__main__":
    main()
