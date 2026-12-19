"""所有导出在独占的临时目录和专用会话进行。"""
import base64
import gzip
import json
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from verify import ROOT, call as _cli


def call(*args):
    # 仅在 Windows 无法启动子进程时重试，不能重放已提交给编辑器的操作。
    for delay in (2, 5, 10, 0):
        try:
            return _cli(*args)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1455 or not delay:
                raise
            time.sleep(delay)


@contextmanager
def review_copy(project):
    doctor = call("doctor")
    if not doctor.get("connected") or not doctor.get("versionMatch"):
        raise RuntimeError("请启动与 CLI 版本一致的嘉立创 EDA 专业版")
    cache = ROOT/".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        copy = shutil.copytree(project, Path(temp)/"review")
        index, = copy.glob("*.eprj3")
        files = {}
        for pattern in ("*.ecfg", "*.esch2", "*.epcb2"):
            file, = copy.rglob(pattern)
            result = call("format","validate","--file",file)
            if not result["ok"] or result["summary"]["error"] or result["summary"]["warning"]:
                raise ValueError(result["problems"][:3])
            files[file.name] = result["summary"]
        sid = call("open","--path",index,"--headless")["sessionId"]
        owned = False
        try:
            time.sleep(3)
            session = next(s for s in call("session","list") if s["sessionId"] == sid)
            owned = session["headless"] and session["origin"]=="cli" and Path(session["path"])==index
            if not owned:
                raise RuntimeError("校验副本会话不一致，未操作该会话")
            yield sid, files, doctor["bridgeVersion"]
        finally:
            if owned:
                call("session","close","--session",sid)


def export_one(sid, kind):
    template = (ROOT/"export_review.js").read_text(encoding="utf-8-sig")
    code = template.replace("EXPORT_SCH",json.dumps(kind.startswith("schematic")))
    code = code.replace("EXPORT_KIND",json.dumps(kind))
    result = call("invoke","--session",sid,"--code",code,"--timeout",80000)
    raw = base64.b64decode(result["data"],validate=True)
    data = gzip.decompress(raw) if result["compressed"] else raw
    if len(data)!=result["size"] or not data:
        raise ValueError("导出大小不一致 "+kind)
    return data
