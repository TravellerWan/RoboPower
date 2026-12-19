"""双路 PCB 装配评审版的生成和原生复检。"""
import argparse
import shutil
import tempfile
import time
from pathlib import Path
from dual_audit import audit_pair
from board_review import make_board
from robopower import load, save, generate
from verify import ROOT, call, expected, parse_net


def validate_board(folder):
    target = folder / "project"
    links = load(folder / "models.json")
    pins = load(folder / "design.json")["pins"]
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        copy = shutil.copytree(target, Path(temp) / "review")
        index, = copy.glob("*.eprj3")
        audit = {}
        for pattern in ("*.ecfg", "*.esch2", "*.epcb2"):
            file, = copy.rglob(pattern)
            result = call("format", "validate", "--file", file)
            if not result["ok"] or result["summary"]["error"] or result["summary"]["warning"]:
                raise ValueError(result["problems"][:3])
            audit[file.name] = result["summary"]
        sid = call("open", "--path", index, "--headless")["sessionId"]
        try:
            time.sleep(3)
            session = next(s for s in call("session","list") if s["sessionId"] == sid)
            if not session["headless"] or session["origin"] != "cli" or Path(session["path"]) != index:
                raise RuntimeError("校验副本会话不一致")
            data = call("invoke", "--session", sid, "--code-file", ROOT/"check_board.js", "--timeout", 70000)
        finally:
            call("session","close","--session",sid)
    audit_result = audit_pair(data["sch_net"],data["pcb_net"])
    data["independent_wiring"] = audit_result
    for kind in ("sch_net","pcb_net"):
        net = data.pop(kind)
        (folder/(kind+".net")).write_text(net,encoding="utf8")
        data[kind+"_match"] = parse_net(net) == expected(pins)
    data["files"] = audit
    data["missing"] = [ref for ref,m in links.items()
                       if (data["models"].get(ref) or {}).get("uuid") != m["3D Model"].split("|")[0]]
    save(folder/"checks.json",data)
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
