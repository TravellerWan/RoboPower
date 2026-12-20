"""RoboPower D3K2 工作台。普通浏览器访问本机，生成、换座和复核均调用同一套离线工程代码。"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from itertools import product
import json
import gzip
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit
import webbrowser
import zipfile

from board_view import TITLES
from connectors import SIGNAL_ROLES, COMPACT_FAMILIES
from draft import CACHE, DEFAULT, ROOT, MOTOR_PLUGS, SIGNAL_HINTS, check_draft, create_draft, draft_files, validate_custom
from production import PROFILES, HAND_THT, EXTERNAL
from protection import screen
from robopower import load
from studio_evidence import review_data, review_board

WEB=ROOT/"studio"
OUT=ROOT/"out"
SCENARIOS=("2","4","plan")
CAN_PLUGS={"JST_XH_3P_2.5_LOCK":"XH 2.50 mm 三针", "KF128_3P_5.08_BOARD":"5.08 mm 三位端子"}
LOADS={"branch_dc_a","branch_peak_a","control_5v_a","peak_ms","external_cap_uf","regen_j","motor_path_drop_v"}
ROLES=list(SIGNAL_ROLES.values())
DEFAULTS=dict(mode="2",voltage=29.4,compact=[],loads={},profile="jlc_smt_mixed",manual=[],smt=[],
              motor=next(iter(MOTOR_PLUGS)),can=next(iter(CAN_PLUGS)),installation={})
PLAN=load(ROOT/"examples"/"plan_12v.json")


def choices(value, valid, label):
    if (not isinstance(value,list) or any(type(v) is not str or v not in valid for v in value)
            or len(set(value))!=len(value)):
        raise ValueError(label+"包含重复或未知选项")


def specification(options):
    """工作台只接受界面字段。文件名、工程名与封装代码全部由程序决定。"""
    if not isinstance(options,dict):
        raise ValueError("请提供工作台参数")
    mode=options.get("mode")
    if mode=="plan":
        validate_custom(options)
        return options
    if mode not in SCENARIOS or set(options)!=set(DEFAULTS):
        raise ValueError("请选择双路、四路或通用规划，补全界面参数")
    profile=options["profile"]
    if (not isinstance(profile,str) or profile not in PROFILES or
        options["motor"] not in tuple(MOTOR_PLUGS) or options["can"] not in tuple(CAN_PLUGS)):
        raise ValueError("请选择受支持的装配方式与线束")
    choices(options["compact"],ROLES,"板座")
    if not isinstance(options["loads"],dict) or set(options["loads"])-LOADS:
        raise ValueError("负载字段不完整")
    if not isinstance(options["installation"],dict) or set(options["installation"])-{
            "bus_off_ohm","fuse_ambient_c","jp1","terminations","can_ends","stubs_m"}:
        raise ValueError("安装设置异常")
    spec=load(DEFAULT)
    spec.update(voltage=options["voltage"],branches=int(mode),assembly_profile=profile,loads=options["loads"])
    if options["installation"]:
        spec["installation"]=options["installation"]
    board=spec["connector_plan"]
    for role,ref in SIGNAL_ROLES.items():
        if ref in options["compact"]:
            board[role]["board_family"]=COMPACT_FAMILIES[role]
    board["motor"]["field_family"]=options["motor"]
    board["can_in"]["field_family"]=options["can"]
    refs=set(template(mode,"000")["pins"])-EXTERNAL-{"F3","F4"}
    choices(options["manual"],refs,"手焊位号")
    choices(options["smt"],refs-HAND_THT-{"J5","J6"},"贴片位号")
    if set(options["manual"]) & set(options["smt"]):
        raise ValueError("同一个元件只能分到一张装配清单")
    if options["smt"] or options["manual"]:
        spec["assembly"]=dict(manual_refs=options["manual"],smt_refs=options["smt"])
    screen(spec)
    return spec


def case_spec(mode,bits):
    if mode not in ("2","4") or not isinstance(bits,str) or len(bits)!=3 or set(bits)-set("01"):
        raise ValueError("无效的板座组合")
    spec=load(DEFAULT)
    spec["branches"]=int(mode)
    for role,bit in zip(SIGNAL_ROLES,bits):
        if bit=="1":
            spec["connector_plan"][role]["board_family"]=COMPACT_FAMILIES[role]
    return spec


def archive(folder):
    # 仅打包本次生成并通过文件清单校验的相对路径，不收集旁边的用户文件。
    record=check_draft(folder)
    buf=BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for name in [*record["files"],"draft_manifest.json"]:
            z.write(folder/name,name)
    return buf.getvalue()


def preview_data(view):
    item={k:view[k] for k in ("kind","pins","rows","assembly","compact","status")}
    if "geometry" in view:
        report=view["geometry"]
        item["svg"]=view["svg"]
        item["layout_check"]=view["layout_check"]
        item["facts"]={k:report[k] for k in ("components","tracks","pins","connected_networks","min_spacing_mm",
                                           "edge_mm","mount_centre_mm","paths_mm","can","copper")}
        item["facts"]["corners"]={k:len(v) if isinstance(v,list) else v for k,v in report["corners"].items()}
    return item


def sample(mode,bits,zip_data):
    CACHE.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=CACHE) as temp:
        target=Path(temp)/"case"
        view=draft_files(target,case_spec(mode,bits))
        item=preview_data(view)
        if mode=="2":
            item["board_source"]=review_board(target)
        if zip_data:
            item["download"]=base64.b64encode(archive(target)).decode("ascii")
            # 浏览器定制版只复用已生成并复查的原生工程目录，别带入基线的工况报告。
            src={p.relative_to(target).as_posix():p.read_bytes().decode("utf-8")
                 for p in (target/"project").rglob("*") if p.is_file()}
            encoded=json.dumps(src,ensure_ascii=False,separators=(",",":")).encode("utf8")
            item["project"]=base64.b64encode(gzip.compress(encoded,compresslevel=4,mtime=0)).decode("ascii")
        return item


@lru_cache(maxsize=5)
def template(mode,bits):
    return sample(mode,bits,False)


def data_interchange(spec):
    if spec.get("mode")=="plan":
        return validate_custom(spec)
    review=screen(spec)
    return {k:review[k] for k in ("motor_state","motor_screen_a","branch_screen_a","voltage_thresholds",
                                  "current_thresholds","auxiliary","motor_startup","regen")}


def bootstrap(offline=False):
    cases={}
    if offline:
        for mode in ("2","4"):
            for values in product("01",repeat=3):
                bits="".join(values)
                cases[mode+bits]=sample(mode,bits,True)
    else:
        cases["2000"]=template("2","000")
        cases["4000"]=template("4","000")
    return dict(offline=offline,review=review_data(),cases=cases,base=DEFAULTS,plan=PLAN,roles=ROLES,
                comparison=load(ROOT/"docs"/"validation"/"d3k2_comparison.json")["runs"],
                presets=load(DEFAULT),compact_codes={SIGNAL_ROLES[r]:k for r,k in COMPACT_FAMILIES.items()},
                titles=dict(TITLES,J5="电机 3",J6="电机 4",F3="电机 3 外接保险",F4="电机 4 外接保险"),
                motors=MOTOR_PLUGS,can=CAN_PLUGS,tht=sorted(HAND_THT|{"J5","J6"}),
                limits=data_interchange(load(DEFAULT)),signal_hints=SIGNAL_HINTS)


def render_page(offline=False, nonce=""):
    page=(WEB/"index.html").read_text(encoding="utf-8")
    page=page.replace("/* STYLE */","\n".join((WEB/name).read_text(encoding="utf-8") for name in ("app.css","sockets.css","review.css","kelvin.css")))
    js="\n".join((WEB/name).read_text(encoding="utf-8") for name in ("design.js","sockets.js","app.js","view.js","guides.js","review_core.js","board_reader.js","trace_review.js","review.js","review_views.js","review_export.js","kelvin.js","actions.js"))
    page=page.replace("/* SCRIPT */",js)
    data=bootstrap(offline)
    data["nonce"]=nonce
    value=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    return page.replace("/* DATA */",value.replace("<",r"\u003c").replace("&",r"\u0026")).encode("utf8")


def save_result(options,output):
    spec=specification(options)
    label={"plan":"plan", "2":"D3K2_2ch", "4":"D3_4ch"}[options["mode"]]
    dest=output/("RoboPower_"+label+"_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    result=create_draft(dest,spec)
    name=next((dest/"project").glob("*.eprj3"),None) if result["kind"]!="plan" else None
    return dest,dict(kind=result["kind"],name=dest.name,folder=str(dest),status=result["status"],
                     entry=name.name if name else "wiring_plan.csv",assembly=result.get("assembly"))


class LocalServer(HTTPServer):
    allow_reuse_address=False

    def __init__(self,output):
        super().__init__(("127.0.0.1",0),StudioHandler)
        self.output=output.resolve()
        self.origin=f"http://127.0.0.1:{self.server_port}"
        self.nonce=secrets.token_urlsafe(24)
        self.jobs={}
        self.last=time.monotonic()
        self.timeout=1
        self.page=None

    def get_request(self):
        sock,address=super().get_request()
        sock.settimeout(6)
        return sock,address


class StudioHandler(BaseHTTPRequestHandler):
    server_version="RoboPower"
    sys_version=""

    def log_message(self,*args):
        pass

    def allowed(self,write=False):
        origin=self.headers.get("Origin")
        return (self.headers.get("Host")==self.server.origin[7:] and
                (origin==self.server.origin or (not write and origin is None)) and
                (not write or (self.headers.get("X-Work-Key")==self.server.nonce and
                               self.headers.get_content_type()=="application/json")))

    def respond(self,data,mime="application/json; charset=utf-8",code=200,filename=None):
        if isinstance(data,dict):
            data=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; "
                         "script-src 'unsafe-inline'; connect-src 'self'; img-src data: blob:; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if filename:
            self.send_header("Content-Disposition",'attachment; filename="'+filename+'"')
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass

    def do_GET(self):
        if not self.allowed():
            return self.respond({"error":"仅限本机工作台"},code=403)
        path=urlsplit(self.path).path
        if path=="/":
            if self.server.page is None:
                self.server.page=render_page(False,self.server.nonce)
            self.server.last=time.monotonic()
            return self.respond(self.server.page,"text/html; charset=utf-8")
        if path.startswith("/zip/") and path[5:] in self.server.jobs:
            folder=self.server.jobs[path[5:]]
            try:
                payload=archive(folder)
            except (OSError,ValueError,KeyError):
                return self.respond({"error":"目录已发生变化，无法打包，请重新生成。"},code=409)
            return self.respond(payload,"application/zip",filename=folder.name+".zip")
        self.respond({"error":"该文件不可用"},code=404)

    def do_POST(self):
        if not self.allowed(True):
            return self.respond({"error":"请从当前工作台操作"},code=403)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 1<=size<=24576:
                raise ValueError("参数文件过大或为空")
            data=json.loads(self.rfile.read(size).decode("utf8"))
            if not isinstance(data,dict):
                raise ValueError("请检查输入参数")
            self.server.last=time.monotonic()
            if self.path=="/api/template":
                return self.respond(template(data["mode"],data["bits"]))
            if self.path=="/api/create":
                folder,result=save_result(data,self.server.output)
                key=secrets.token_urlsafe(18)
                self.server.jobs[key]=folder
                result["key"]=key
                return self.respond(result)
            if self.path=="/api/open":
                # 只响应用户对本次生成目录的明确点击，不接受任意文件或软件路径。
                folder=self.server.jobs.get(data.get("key"))
                if folder and folder.is_dir() and folder.resolve().parent==self.server.output and os.name=="nt":
                    os.startfile(str(folder))  # 仅由工作台按钮触发
                    return self.respond({"ok":True})
                raise ValueError("文件夹不可用，请按下方路径查看")
            if self.path=="/api/ping":
                return self.respond({"ok":True})
            self.respond({"error":"未定义的操作"},code=404)
        except (KeyError,ValueError,TypeError,RecursionError,UnicodeError) as exc:
            self.respond({"error":str(exc)[:450] or "请核对输入值"},code=422)
        except OSError:
            self.respond({"error":"无法写入新的目录。请检查磁盘空间和目录权限。"},code=500)
        except Exception:
            self.respond({"error":"生成未完成，请重新打开工作台并检查依赖。"},code=500)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",type=Path,help="生成单文件工作台及预置样例，不开浏览器")
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    if args.offline:
        args.offline.parent.mkdir(exist_ok=True,parents=True)
        content=render_page(True)
        with args.offline.open("xb") as f:
            f.write(content)
        print(args.offline,len(content))
        return
    with LocalServer(OUT) as server:
        server.page=render_page(False,server.nonce)
        url=server.origin+"/"
        print("RoboPower",url,"关闭页面并闲置 15 分钟后服务自动退出。",flush=True)
        if not args.no_browser:
            webbrowser.open_new_tab(url)
        try:
            while time.monotonic()-server.last < 900:
                server.handle_request()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
