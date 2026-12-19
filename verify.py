import base64
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from robopower import load, save

ROOT = Path(__file__).resolve().parent


def call(*args):
    cli = os.getenv("LCEDA_EXE","lceda-pro")
    proc = subprocess.run([cli,*map(str,args)],capture_output=True,timeout=100)
    result = json.loads(proc.stdout.decode("utf-8-sig"))
    if not result.get("ok") or proc.returncode:
        raise RuntimeError(str(result.get("error",proc.stderr))[:900])
    return result["value"]


def parse_net(text):
    groups = {}
    for block in re.findall(r"(?ms)^\(\s*(.*?)^\)",text.replace("\r","")):
        name,*lines = block.strip().splitlines()
        groups[name.strip()] = sorted(s.split()[0] for s in lines if s.strip())
    return groups


def expected(pins):
    groups = {}
    for ref,nets in pins.items():
        for i,net in enumerate(nets,1):
            groups.setdefault(net,[]).append(f"{ref}-{i}")
    return {k:sorted(v) for k,v in groups.items()}


def extract(data,extension):
    raw = base64.b64decode(data)
    if raw.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            raw = archive.read(next(k for k in archive.namelist() if k.lower().endswith(extension)))
    return raw


def verify(folder):
    doctor = call("doctor")
    if not doctor["connected"] or not doctor["versionMatch"]:
        raise RuntimeError("请检查桌面客户端和 CLI 版本")
    cache = ROOT/".cache"
    cache.mkdir(exist_ok=True)
    design = load(folder/"design.json")
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        work = shutil.copytree(folder/"project",Path(temp)/"copy")
        index, = work.glob("*.eprj3")
        files = {}
        for src in work.rglob("*"):
            if src.suffix in (".ecfg",".esch2"):
                result = call("format","validate","--file",src)
                if not result["ok"] or result["summary"]["error"]:
                    raise ValueError(result["problems"][:3])
                files[src.name] = result["summary"]
        sid = call("open","--path",index,"--headless")["sessionId"]
        owned = False
        try:
            time.sleep(3)
            session = next(s for s in call("session","list") if s["sessionId"]==sid)
            if Path(session["path"])!=index or not session["headless"] or session["origin"]!="cli":
                raise RuntimeError("后台工程路径不符")
            owned = True
            result = call("invoke","--session",sid,"--code-file",ROOT/"readback.js","--timeout",70000)
        finally:
            if owned:
                call("session","close","--session",sid)
    (folder/"native.csv").write_bytes(extract(result["bom"],".csv"))
    (folder/"schematic.png").write_bytes(extract(result["png"],".png"))
    (folder/"native.net").write_text(result["net"],encoding="utf8")
    nets = parse_net(result["net"])
    table = (folder/"native.csv").read_bytes()
    try:
        text = table.decode("utf-16" if table.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError:
        text = table.decode("gb18030")
    rows = csv.reader(text.splitlines(),delimiter=chr(9) if chr(9) in text.splitlines()[0] else ",")
    next(rows)
    actual = {}
    for row in rows:
        if not row or not any(field.strip() for field in row):
            continue
        refs = re.findall(r"[A-Z]+[0-9]+",row[3])
        if len(refs)!=int(row[1]):
            raise ValueError("BOM 数量不一致")
        actual.setdefault(row[2],[]).extend(refs)
    equal = {k:sorted(v) for k,v in actual.items()}=={k:sorted(v) for k,v in design["bom"].items()}
    report = dict(bom=actual,bom_matches=equal,version=doctor["bridgeVersion"],files=files,drc=result["drc"],nets=nets,
                  matches=nets==expected(design["pins"]))
    save(folder/"readback.json",report)
    if not equal or not report["matches"] or report["drc"]!=[]:
        raise ValueError(str(report)[:1200])
    print(folder, len(nets), "个网络一致，原理图 DRC 为空")


if __name__ == "__main__":
    for path in sys.argv[1:]:
        verify(Path(path))

