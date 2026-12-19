"""在嘉立创普通窗口中复核一份 D3 双路副本。保留窗口及其目录，不触碰已有会话。"""
from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
import time

from copper import pour_records,merge_copper
from draft import check_draft
from robopower import load, save
from verify import ROOT,call,expected,parse_net


def validate_files(project, invoke=call):
    files={}
    for ext in ("*.ecfg","*.esch2","*.epcb2"):
        file, = project.rglob(ext)
        result=invoke("format","validate","--file",file)
        if not result.get("ok") or result["summary"]["error"] or result["summary"]["warning"]:
            raise ValueError(result.get("problems",[])[:4])
        files[file.name]=result["summary"]
    return files


def matches(entry, sid, index):
    return (entry.get("status")!="closed" and entry.get("sessionId")==sid and entry.get("origin")=="cli" and
            entry.get("headless") is False and bool(entry.get("path")) and
            Path(entry["path"]).resolve()==index.resolve())


def in_use(sessions):
    # 空白主界面不会占用工程。任一其他命令行会话或已打开的项目占用时推迟。
    return any(s.get("status")!="closed" and
               (s.get("origin")!="user" or s.get("path") or s.get("headless")) for s in sessions)


def snapshot(sid,index,exclusive=True):
    entries=call("session","list")
    mine=[s for s in entries if matches(s,sid,index)]
    if len(mine)!=1:
        raise RuntimeError("会话与普通窗口副本不匹配，未操作")
    if exclusive and in_use([s for s in entries if s["sessionId"]!=sid]):
        raise RuntimeError("有其他工程在编辑，停止本轮编辑器操作")
    return mine[0]


def drc_clear(report):
    return bool(isinstance(report,dict) and report.get("state")=="passed" and
                report.get("totalCount")==0 and not report.get("failedItems"))


def copper_complete(data):
    return (data.get("boundaries")==data.get("fills")==2 and data.get("ratlines")==0
            and not data.get("more"))


def summarize(result, design, drops, rebuilt):
    schematic=parse_net(result["sch_net"])
    board=parse_net(result["pcb_net"])
    goal=expected(design["pins"])
    copper=result["copper"]
    report = dict(schematic_equal=schematic==goal, pcb_equal=board==goal,
                  schematic_networks=len(schematic), pcb_networks=len(board),
                  schematic_drc=result["sch_drc"], pcb_drc=result["pcb_drc"],copper=copper,
                  model_links=sum(bool(x) for x in result["models"].values()),
                  components=len(result["models"]),teardrops_saved=drops,hardware_released=False)
    report["passed"]=bool(report["schematic_equal"] and report["pcb_equal"] and
        report["schematic_drc"]==[] and drc_clear(report["pcb_drc"]) and
        copper_complete(copper) and drops>0 and rebuilt==2 and len(result["models"])==len(design["pins"]))
    return report


def run(folder):
    if check_draft(folder)["kind"]!="pcb":
        raise ValueError("仅接受 D3 双路 PCB 草稿")
    source=folder/"project"
    originals=validate_files(source)
    doctor=call("doctor")
    if doctor["connected"] and not doctor["versionMatch"]:
        raise RuntimeError("编辑器和 CLI 版本不一致")
    existing=call("session","list") if doctor["connected"] else []
    if in_use(existing):
        raise RuntimeError("另一个工程或会话正在使用嘉立创，推迟复核")
    cache=ROOT/".cache"
    work=Path(tempfile.mkdtemp(prefix="native_d3_"+datetime.now().strftime("%Y%m%d_"),dir=cache))
    project=shutil.copytree(source,work/"project")
    index,=project.glob("*.eprj3")
    pcb,=project.rglob("*.epcb2")
    source_bytes=pcb.read_bytes()
    drops=source_bytes.count(b'{"type":"TEARDROP"')
    if drops!=load(folder/"geometry.json")["copper"]["teardrops"]:
        raise ValueError("源工程泪滴数不符")
    print("复核副本",work.name,flush=True)
    # 默认普通窗口，绝不传 --headless、--destroy 或切换用户全局模式。
    sid=call("open","--path",index)["sessionId"]
    if any(s.get("sessionId")==sid for s in existing):
        raise RuntimeError("编辑器返回了已有会话")
    owned=False
    try:
        time.sleep(3)
        for _ in range(12):
            time.sleep(.55)
            if any(matches(s,sid,index) for s in call("session","list")):
                owned=True
                break
        if not owned:
            raise RuntimeError("新会话未通过路径或可见性检查")
        return review(folder,work,index,pcb,sid,source_bytes,drops,originals)
    finally:
        if owned:
            snapshot(sid,index,exclusive=False)
            call("session","close","--session",sid)
            print("已释放本次会话，保留普通窗口及副本",flush=True)


def extract_editor_fill(folder,work,saved):
    """编辑器会增写 PRIMITIVE 等显示偏好。只提取重铺结果，严查干净副本。"""
    release=shutil.copytree(folder/"project",work/"verified"/"project")
    file,=release.rglob("*.epcb2")
    original=file.read_text(encoding="utf-8-sig")
    fills=pour_records(saved.decode("utf-8-sig"))
    if set(fills)!=set(pour_records(original)):
        raise ValueError("重铺前后边界标识不同")
    bare="".join(line for line in original.splitlines(keepends=True)
                 if not line.startswith('{"type":"POURED"'))
    file.write_bytes(merge_copper(bare,fills).encode("utf-8"))
    if len(pour_records(file.read_text(encoding="utf8")))!=2:
        raise ValueError("缺少原生填充")
    return validate_files(release),sha256(file.read_bytes()).hexdigest()


def review(folder,work,index,pcb,sid,source_bytes,drops,originals):
    project=work/"project"
    snapshot(sid,index)
    doctor=call("doctor")
    if not doctor["connected"] or not doctor["versionMatch"]:
        raise RuntimeError("桥接版本不一致")
    mode=call("mode","query")["mode"]
    print("已确认独立普通窗口",mode,doctor["bridgeVersion"],flush=True)
    snapshot(sid,index)
    for retry in range(6):
        snapshot(sid,index)
        if call("invoke","--session",sid,"--code",
                "return Boolean(await eda.dmt_Project.waitForReady())","--timeout",25000):
            break
        time.sleep(2)
    else:
        raise RuntimeError("工程未就绪，无写入")
    snapshot(sid,index)
    result=call("invoke","--session",sid,"--code-file",ROOT/"check_board.js","--timeout",80000)
    save(work/"before.json",result)
    pre=summarize(result,load(folder/"design.json"),drops,2)
    print("重铺前",str(pre)[:710],flush=True)
    snapshot(sid,index)
    rebuilt=call("invoke","--session",sid,"--code-file",ROOT/"rebuild_copper.js","--timeout",80000)
    if rebuilt["count"]!=2 or not drc_clear(rebuilt["drc"]):
        raise RuntimeError("重铺铜未通过 "+str(rebuilt)[:700])
    snapshot(sid,index)
    result=call("invoke","--session",sid,"--code-file",ROOT/"check_board.js","--timeout",80000)
    save(work/"after.json",result)
    for _ in range(24):
        time.sleep(.35)
        try:
            saved=pcb.read_bytes()
            if saved!=source_bytes and len(pour_records(saved.decode("utf-8-sig")))==2:
                break
        except (OSError,UnicodeError,ValueError):
            pass
    else:
        raise RuntimeError("未确认重铺铜写入磁盘")
    new_count=saved.count(b'{"type":"TEARDROP"')
    report=summarize(result,load(folder/"design.json"),new_count,rebuilt["count"])
    raw_validation=call("format","validate","--file",pcb)
    raw_errors=[dict(code=p["code"],type=p.get("type"),field=p.get("field"))
                for p in raw_validation.get("problems",[]) if p.get("severity") in ("error","warning")]
    verified_validation,verified_hash=extract_editor_fill(folder,work,saved)
    report.update(source_sha256=sha256(source_bytes).hexdigest(),saved_sha256=sha256(saved).hexdigest(),
                  version=doctor["bridgeVersion"],mode=mode,source_validation=originals,
                  raw_save_problems=raw_errors, verified_sha256=verified_hash,
                  verified_validation=verified_validation,before=pre,rebuilt=rebuilt,
                  original_teardrops=drops, headless=False)
    known=dict(code="SCHEMA_REQUIRED",type="PRIMITIVE",field="display")
    report["passed"]=(report["passed"] and new_count==drops and pre["passed"]
                      and all(p==known for p in raw_errors))
    save(work/"report.json",report)
    print("重铺后",str(report)[:640],flush=True)
    if drc_clear(result["pcb_drc"]) and copper_complete(result["copper"]):
        exports=work/"exports"
        exports.mkdir()
        shutil.copyfile(folder/"design.json",work/"design.json")
        # 在同一副本内导出用于对照的原生数据，不为导出重复开窗。
        from eda_session import export_one
        for kind,name in (("schematic","schematic.png"),("gerber","gerber_review.zip"),
                          ("ipc356","netlist.ipc"),("placement","placement.csv")):
            snapshot(sid,index)
            try:
                data=export_one(sid,kind)
            except (RuntimeError,ValueError,OSError) as error:
                print(kind,"未导出",str(error)[:160],flush=True)
                continue
            (exports/name).write_bytes(data)
            print(kind,len(data),flush=True)
    if not report["passed"]:
        raise RuntimeError("原生检查尚有差异，见本地报告")
    check_draft(folder)
    return work


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--window",action="store_true",help="打开单独的普通窗口复核，完成后保留窗口")
    args=parser.parse_args()
    if args.window:
        print("复核通过",run(args.folder))
    else:
        print(validate_files(args.folder/"project"))
