"""Rev C 评审资料导出。所有文件都来自同一份工程的后台副本。"""
import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import tarfile
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from board_review import MOUNTS
from copper import generate_c
from material_review import audit_materials
from production import build_production_report, write_production_files
from dual_audit import contract_for
from eda_session import call, export_one, review_copy
from review_3d import check_readback
from robopower import load, save
from verify import ROOT


OUTPUTS = {
    "schematic":"schematic.png", "schematic_svg":"schematic.svg",
    "gerber":"gerber_review.zip", "bom":"bom.csv", "bom_excel":"bom.xlsx",
    "placement":"positions.csv", "placement_excel":"positions.xlsx",
    "ipc356":"netlist.ipc", "probe":"flying_probe.zip",
    "odb":"odb_review.tgz", "dxf":"board.dxf", "pcb":"board.pdf",
    "board_step":"assembly.step", "assembly":"assembly_obj.zip",
}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def table(data):
    encoding="utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig"
    text=data.decode(encoding)
    delimiter="\t" if "\t" in text.splitlines()[0] else ","
    return list(csv.DictReader(io.StringIO(text,newline=""),delimiter=delimiter))


def angles_for(revision):
    if revision == "D":
        from board_d import ANGLES
        return ANGLES
    return {"D3":180,"R1":180}


def verify_tables(bom, placement, design, positions, models):
    angles=angles_for(design.get("revision","C"))
    expected = {ref:part for part,refs in design["bom"].items() for ref in refs}
    actual = {}
    packages = {}
    for row in table(bom):
        refs = [s.strip() for s in row["Designator"].split(",")]
        require(len(refs)==int(row["Quantity"]), "BOM 行数量不符")
        for ref in refs:
            require(ref not in actual, f"BOM 重复 {ref}")
            actual[ref] = row["Comment"]
            packages[ref] = row["Footprint"]
            chosen=models.get(ref,{})
            if chosen.get("supplier_match",True) and chosen.get("Manufacturer Part"):
                require(row["Manufacturer Part"]==chosen["Manufacturer Part"],f"{ref} 候选型号与 BOM 冲突")
    require(expected==actual, "BOM 位号或标称值与原理图不一致")
    seen=set()
    for row in table(placement):
        ref=row["Designator"]
        require(ref not in seen and ref in positions and ref in actual, f"坐标未知或重复 {ref}")
        seen.add(ref)
        require(row["Footprint"]==packages[ref] and row["Device"]==expected[ref],f"{ref} 封装或器件名不一致")
        require(row["Layer"]=="T",f"{ref} 装配层不符")
        require(float(row["Rotation"])==angles.get(ref,0),f"{ref} 旋转角不符")
        mechanical = 2 if ref=="U1" else 0
        require(int(row["Pins"])==len(design["pins"][ref])+mechanical,f"{ref} 焊盘总数不符")
        for key, target in zip(("Ref X","Ref Y"),positions[ref]):
            value=row[key].strip().lower()
            require(value.endswith("mm") and abs(float(value[:-2])-target)<.01,f"{ref} {key} 不符")
    require(seen==set(expected)==set(positions), "坐标表缺失位号")
    return {"bom_refs":len(actual),"placement_refs":len(seen),"mechanical_pads_on_U1":2}


def verify_ipc(data, revision="C"):
    text=data.decode("utf-8-sig")
    require("IPC-D-356A" in text and text.strip().endswith("999"),"IPC 文件不完整")
    actual={}
    for line in text.splitlines():
        match=re.match(r"^(?:317|327|367)(\S+)\s+([A-Z]+\d+)\s*-(\d+)\s",line)
        if match:
            name,ref,number=match.groups()
            pin=f"{ref}-{number}"
            require(pin not in actual,"IPC 重复脚 "+pin)
            actual[pin]=name
    expected={pin:n for n,pins in contract_for(revision).items() for pin in pins.split()}
    errors=[(k,expected.get(k),actual.get(k)) for k in sorted(expected.keys()|actual.keys())
            if expected.get(k)!=actual.get(k)]
    require(not errors,f"IPC 端子核对失败 {errors[:8]}")
    return {"ipc_pins":len(actual),"ipc_nets":len(set(actual.values()))}


def verify_gerber(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(z.testzip() is None,"Gerber CRC 错误")
        files=z.namelist()
        require(len(files)==len(set(files)),"Gerber 文件重名")
        for suffix in (".GTL",".GBL",".GKO",".GTO",".GTS",".GBS",".GTP"):
            member,=[f for f in files if f.upper().endswith(suffix)]
            layer=z.read(member)
            require(layer.strip().endswith(b"M02*") and b"%MOMM*%" in layer,member+" 单位或结束标志不符")
            if suffix in (".GTL",".GBL"):
                require(0<layer.count(b"G36*")==layer.count(b"G37*"),member+" 缺填充区")
        for file in ("Drill_PTH_Through.DRL","Drill_PTH_Through_Via.DRL","Drill_NPTH_Through.DRL"):
            drill=z.read(file)
            require(b"METRIC" in drill and drill.strip().endswith(b"M30"),file+" 钻孔数据不完整")
        outline,=[f for f in files if f.endswith(".GKO")]
        edges=z.read(outline)
        require(b"%FSLAX45Y45*%" in edges, "无法解码板框精度")
        corners=[(int(x)/100000,int(y)/100000) for x,y in re.findall(rb"X(-?[0-9]+)Y(-?[0-9]+)D0[12][*]",edges)]
        require(len(corners)==5 and corners[0]==corners[-1] and
                set(corners)=={(0,0),(120,0),(120,82),(0,82)} and
                all(x==a or y==b for (x,y),(a,b) in zip(corners,corners[1:])),"板框未闭合或尺寸不符")
        holes=z.read("Drill_NPTH_Through.DRL").decode()
        tools=re.findall(r"(?m)^T\d+C([\d.]+)",holes)
        require(list(map(float,tools))==[3.2],"非金属化安装孔径不符")
        pts=[(float(x),float(y)) for x,y in re.findall(r"(?m)^X([\d.]+)Y([\d.]+)",holes)]
        require(sorted(pts)==sorted(MOUNTS),"安装孔数量或坐标不符")
        return {"outline_mm":[120,82],"gerber_files":len(files),"npth_mm":3.2,"mounts":pts,"copper_layers":2}


def verify_document(kind,data):
    if kind in ("bom_excel","placement_excel","probe","assembly"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(z.testzip() is None,"ZIP 内容损坏")
            if kind=="assembly":
                obj,=[n for n in z.namelist() if n.endswith(".obj")]
                require(b"\nf " in z.read(obj) and any(n.endswith(".mtl") for n in z.namelist()),"OBJ 缺三角面或材质")
            elif kind=="probe":
                member,=[n for n in z.namelist() if n.endswith(".json")]
                require(bool(json.loads(z.read(member))),"飞针数据为空")
            else:
                for name in ("xl/workbook.xml","xl/worksheets/sheet1.xml"):
                    ElementTree.fromstring(z.read(name))
    elif kind=="odb":
        with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as archive:
            require(all(any(n.endswith(k) for n in archive.getnames()) for k in
                        ("/profile","/top_layer/features","/bottom_layer/features")),"ODB++ 缺关键层")
    elif kind=="board_step":
        require(data.startswith(b"ISO-10303-21;") and data.strip().endswith(b"END-ISO-10303-21;")
                and b"DATA;" in data and b"PRODUCT(" in data,"STEP 不完整")
    elif kind=="dxf":
        require(b"SECTION" in data and data.strip().endswith(b"EOF"),"DXF 不完整")
    elif kind=="pcb":
        require(data.startswith(b"%PDF-") and b"%%EOF" in data[-100:],"PDF 不完整")
    elif kind=="schematic_svg":
        require(ElementTree.fromstring(data).tag.endswith("svg"),"原理图 SVG 无效")
    elif kind=="schematic":
        require(data.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND" in data[-16:],"原理图 PNG 不完整")


def hashes(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob("*")) if p.is_file()}


def check_mount_clearance(assembly, radius=4.0):
    """根据本版 OBJ 顶侧实体顶点，做保守的平面外接矩形退让检查。"""
    with zipfile.ZipFile(io.BytesIO(assembly)) as z:
        obj,=[n for n in z.namelist() if n.endswith(".obj")]
        vertices=[tuple(map(float,line.split()[1:4])) for line in z.read(obj).splitlines()
                  if line.startswith(b"v ")]
    body=[(x,y) for x,y,z in vertices if z>.25]
    require(body and 0<=min(x for x,y in body) and max(x for x,y in body)<=120 and
            min(y for x,y in body)>=0 and max(y for x,y in body)<=82,
            "模型缺失或顶面实体超出板框")
    terminal=[(x,y) for x,y in body if x>84 and y>66]
    require(len(terminal)>10,"未识别右上端子模型")
    x0,y0=min(x for x,y in terminal),min(y for x,y in terminal)
    x1,y1=max(x for x,y in terminal),max(y for x,y in terminal)
    require(x1-x0>16 and y1-y0>6,"端子参考模型尺寸异常")
    x,y=MOUNTS[-1]
    clearance=(max(x0-x,0,x-x1)**2+max(y0-y,0,y-y1)**2)**.5
    require(clearance>=radius,"J4 外壳与安装位退让不足")
    for u,v in MOUNTS:
        require(min((x-u)**2+(y-v)**2 for x,y in body)>=radius**2,
                "模型顶点进入安装位退让区")
    return {"j4_body_bbox_mm":[round(v,3) for v in (x0,y0,x1,y1)],
            "j4_to_hole_center_mm":round(clearance,3),"screen_radius_mm":radius,
            "physical_fit_checked":False}


def validate_exports(folder):
    data=folder/"exports"
    for kind,name in OUTPUTS.items():
        verify_document(kind,(data/name).read_bytes())
    with zipfile.ZipFile(data/OUTPUTS["probe"]) as z:
        probe=json.loads(z.read(next(n for n in z.namelist() if n.endswith(".json"))))
    points=load(folder/"positions.json")
    revision=load(folder/"design.json").get("revision","C")
    angles=angles_for(revision)
    require(probe["lengthUnit"]=="mil","飞针坐标单位有变")
    present=set()
    for rec in probe["components"]["rows"]:
        _,ref,side,x,y,angle=rec[:6]
        require(ref not in present and ref in points and side=="T","飞针位号重复或装配面不符")
        require(max(abs(a*.0254-b) for a,b in zip((x,y),points[ref]))<.01,"飞针位置冲突 "+ref)
        require(float(angle)%360==angles.get(ref,0),"飞针角度冲突 "+ref)
        present.add(ref)
    require(present==set(points),"飞针数据位号缺失")
    report=verify_gerber((data/OUTPUTS["gerber"]).read_bytes())
    report["probe_refs"]=len(present)
    report["mechanical"]=check_mount_clearance((data/OUTPUTS["assembly"]).read_bytes())
    report.update(verify_ipc((data/OUTPUTS["ipc356"]).read_bytes(),revision))
    report.update(verify_tables((data/OUTPUTS["bom"]).read_bytes(),(data/OUTPUTS["placement"]).read_bytes(),
                                load(folder/"design.json"),load(folder/"positions.json"),load(folder/"models.json")))
    return report


def export_package(work):
    revision=load(work/"design.json").get("revision","C")
    target=work/"project"
    fingerprint=hashes(target)
    out=work/"exports"
    out.mkdir()
    with review_copy(target) as (sid,audit,version):
        data=call("invoke","--session",sid,"--code-file",ROOT/"check_board.js","--timeout",70000)
        check_readback(work,data,load(work/"design.json")["pins"],load(work/"models.json"),audit,version)
        for kind,name in OUTPUTS.items():
            content=export_one(sid,kind)
            (out/name).write_bytes(content)
            print(name,len(content),flush=True)
    require(fingerprint==hashes(target),"导出期间源文件发生变化")
    report=validate_exports(work)
    report["materials"]=audit_materials(work,table((out/OUTPUTS["bom"]).read_bytes()))
    production = build_production_report(work)
    write_production_files(work,production)
    report["production"] = {k: production[k] for k in ("profile", "profile_title", "counts",
                                                        "smt_refs", "hand_refs", "external_refs")}
    report.update(revision=revision,release_for_production=False,version=version,
                  timestamp=datetime.now().astimezone().isoformat(),project_sha256=fingerprint,
                  export_sha256=hashes(out))
    audit_names = ["checks.json","material_review.csv","material_review.json",
                   "design.json","models.json","positions.json","copper.json",
                   "hardware_review.json","sch_net.net","pcb_net.net","wiring.csv",
                   "parts.csv","battery_lead.csv","bom.csv","production_review.json",
                   "smt_bom.csv","hand_assembly.csv","external_harness.csv"]
    if revision=="D":
        audit_names.extend(("interfaces.csv","rs02_harness.csv","connector_plan.json",
                            "connector_plan.csv","layout_review.json"))
    report["audit_sha256"]={name:hashlib.sha256((work/name).read_bytes()).hexdigest()
                             for name in audit_names}
    save(work/"manifest.json",report)
    (work/"REVIEW_ONLY.md").write_text(
        f"# RoboPower Rev {revision} · 仅限设计评审\n\n"
        "打开 project/RoboPower_2.eprj3，保持工程目录完整。"
        "exports 为原生导出，manifest.json 记录哈希和检查结果。\n\n"
        "先查看 material_review.csv、production_review.csv、connector_plan.csv 与 hardware_review.json。"
        "位号和网络核对通过不代表实物合格。"
        "安装孔位置、接口和保护仍待实测，外接保险、独立断能、预充和制动吸收未形成完整系统。"
        "禁止直接下单、连接电池带载或安装到外骨骼上。\n",encoding="utf8")
    return report


def build_release(destination, revision="C", spec=None):
    destination=destination.resolve()
    require(not destination.exists() and not destination.is_symlink(),"请使用不存在的新目录")
    cache=ROOT/".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        work=Path(tmp)/"dual_review"
        if revision=="D":
            from board_d import generate_d
            generate_d(work, spec)
        elif revision=="C" and spec is None:
            generate_c(work)
        else:
            raise ValueError("仅 Rev D 支持配置文件")
        export_package(work)
        shutil.copytree(work,destination)
        require(hashes(work)==hashes(destination),"复制后文件哈希不一致")
    return destination


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--offline-check",action="store_true")
    parser.add_argument("--revision",choices=("C","D"),default="C")
    parser.add_argument("--spec",type=Path)
    args=parser.parse_args()
    if args.offline_check:
        report=load(args.folder/"manifest.json")
        require(report.get("release_for_production") is False,"缺少仅评审标志")
        require(report["export_sha256"]==hashes(args.folder/"exports"),"导出哈希不一致")
        require(report["project_sha256"]==hashes(args.folder/"project"),"工程哈希不一致")
        for filename,expected in report["audit_sha256"].items():
            require(Path(filename).name==filename and filename not in (".",".."),"清单路径异常")
            require(hashlib.sha256((args.folder/filename).read_bytes()).hexdigest()==expected,
                    "审查记录已变更 "+filename)
        actual=validate_exports(args.folder)
        require(all(report.get(k)==v for k,v in json.loads(json.dumps(actual)).items()),"记录与文件复核结果不一致")
        print(actual)
    else:
        print(build_release(args.folder,args.revision,load(args.spec) if args.spec else None))


if __name__=="__main__":
    main()
