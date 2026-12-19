"""从已核对的器件清单把模型属性写入独立工程副本。"""
import json
import csv
from pathlib import Path
from native import compact, key
from robopower import load, save

FIELDS = ("Manufacturer Part","Supplier Part","library_package","3D Model Title",
          "3D Model","3D Model Transform","device_id","Manufacturer","evidence","footprint_id")


def bindings(folder, selection):
    # 不把仅外形匹配的模型写成已选商城料。
    board=folder/"project"
    for file in [*board.rglob("*.esch2"),*board.rglob("*.epcb2")]:
        rows=[]
        scope=""
        lookup={}
        by_device={}
        for line in file.read_text(encoding="utf8").splitlines():
            h,v=map(json.loads,line[:-1].split("||",1))
            if h["type"]=="DOCHEAD":
                scope=v["docType"]
                doc=v["uuid"]
            rows.append((scope,doc,h,v))
            if scope in ("PCB","SCH_PAGE") and h["type"]=="ATTR":
                lookup.setdefault(v["parentId"],{})[v["key"]]=v["value"]
        by_ref={}
        for component,attrs in lookup.items():
            ref=attrs.get("Designator")
            if ref not in selection:
                continue
            selected=selection[ref]
            props={k:v for k,v in selected.items() if k in ("3D Model Title","3D Model","3D Model Transform")}
            props["3D Model"]=props["3D Model"].split("|")[0]
            if selected.get("supplier_match",True):
                props.update({k:selected[k] for k in ("Manufacturer","Manufacturer Part")})

            by_ref[component]=props
            dev=attrs["Device"]
            if dev in by_device and by_device[dev]!=props:
                raise ValueError("共用器件型号不同 "+ref)
            by_device[dev]=props
        if len(by_ref)!=len(selection):
            raise ValueError((file,len(by_ref),len(selection)))
        output=[]
        for scope,doc,h,v in rows:
            if scope=="DEVICE" and h["type"]=="META" and doc in by_device:
                v["attributes"].update(by_device[doc])
            if scope=="PCB" and h["type"]=="COMPONENT" and h["id"] in by_ref:
                v["attrs"].update(by_ref[h["id"]])
            output.append((h,v))
            if scope in ("PCB","SCH_PAGE") and h["type"]=="ATTR" and v["key"]=="Device" and v["parentId"] in by_ref:
                for field,value in by_ref[v["parentId"]].items():
                    output.append((dict(h,id=key("binding:"+doc+v["parentId"]+field)),dict(v,key=field,value=value)))
        text=[]
        n=0
        for h,v in output:
            if h["type"]=="DOCHEAD":
                n=0
            else:
                n+=1
                h["ticket"]=n
            text.append(compact(h)+"||"+compact(v)+"|\n")
        file.write_bytes("".join(text).encode())
    save(folder/"models.json",selection)
    with (folder/"parts.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["位号","候选型号","商城编号","参考封装","模型","状态"])
        for ref,entry in selection.items():
            match=entry.get("supplier_match",True)
            writer.writerow([ref,entry["Manufacturer Part"] if match else "",entry["Supplier Part"] if match else "",
                             entry["library_package"],entry["3D Model Title"],"候选，核对实物" if match else "仅外形参考"])
