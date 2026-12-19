"""保留新建板的两层原生填充，避免覆盖用户正在编辑的 PCB。"""
import json
import tempfile
import time
from pathlib import Path

from board_review import make_board
from eda_session import call, review_copy
from native import compact
from robopower import generate, load, save
from verify import ROOT


def pour_records(source):
    records = {}
    for row in source.splitlines():
        if not row.startswith('{"type":"POURED"'):
            continue
        header, body = map(json.loads, row.rstrip("|").split("||",1))
        index = json.loads(header["id"])
        kind, parent = index[:2]
        if kind != "POURED" or parent in records or not body.get("pourFill"):
            raise ValueError("覆铜数据重复或为空")
        records[parent] = (header, body)
    return records


def merge_copper(source, fills):
    """只合并编辑器生成的填充，不带回用户信息或临时工程元数据。"""
    if len(fills)!=2 or pour_records(source):
        raise ValueError("仅接受新生成的双层板")
    lines = []
    ticket = 0
    layers = set()
    for row in source.splitlines():
        header, body = map(json.loads,row[:-1].split("||",1))
        if header["type"]=="DOCHEAD":
            ticket=0
        else:
            ticket+=1
            header["ticket"]=ticket
        lines.append(compact(header)+"||"+compact(body)+"|\n")
        if header["type"]=="POUR":
            if body["netName"]!="GND" or body["keepIsland"] or body["layerId"] in layers:
                raise ValueError("覆铜必须接地、无孤岛并位于不同层")
            layers.add(body["layerId"])
            h,b = fills[header["id"]]
            ticket+=1
            lines.append(compact(dict(h,ticket=ticket))+"||"+compact(b)+"|\n")
    if layers!={1,2}:
        raise ValueError("上下层覆铜缺失")
    return "".join(lines)


def generate_c(folder):
    source = ROOT/"examples"
    generate(load(source/"dual.json"),load(source/"harness.json"),folder)
    make_board(folder,load(source/"board_stack.json"),load(source/"dual_models.json"),rev_c=True)
    pour_board(folder, "C")


def pour_board(folder, revision):
    target = folder/"project"
    pcb, = target.rglob("*.epcb2")
    original = pcb.read_text(encoding="utf8")
    with review_copy(target) as (sid, _, version):
        entry = next(s for s in call("session","list") if s["sessionId"]==sid)
        snapshot, = Path(entry["path"]).parent.rglob("*.epcb2")
        result = call("invoke","--session",sid,"--code-file",ROOT/"rebuild_copper.js","--timeout",75000)
        if result.get("count") != 2:
            raise ValueError("编辑器返回的填充数量异常")
        last_error = "未发现填充记录"
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            try:
                fills=pour_records(snapshot.read_text(encoding="utf8"))
                if len(fills)==2:
                    break
            except (OSError, ValueError) as problem:
                last_error = str(problem)[:140]
            time.sleep(.3)
        else:
            raise RuntimeError("覆铜回读超时 "+last_error)
    merged=merge_copper(original,fills)
    with tempfile.TemporaryDirectory(dir=ROOT/".cache") as temp:
        test=Path(temp)/pcb.name
        test.write_bytes(merged.encode())
        validation=call("format","validate","--file",test)
        if not validation["ok"] or validation["summary"]["warning"]:
            raise ValueError(validation["problems"][:3])
        if pcb.read_text(encoding="utf8")!=original:
            raise ValueError("板图在验证过程中发生变化")
        test.replace(pcb)
    save(folder/"copper.json",dict(revision=revision,version=version,result=result))
    print("已写入上下层 GND 覆铜，等待重开验证",flush=True)
