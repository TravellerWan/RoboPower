"""只核对候选规格，不能替代器件选型、实物测量或使用许可。"""
import csv
import re

from robopower import load, save

# 额定电压是规格下限，封装栏指当前板上的焊盘定义。
PASSIVES = {
    "C1": ("100n_0805","C_0805",100,100),
    "C3": ("4u7_100V","SMD_1206",4700,100),
    "C4": ("10u_16V","SMD_1206",10000,16),
    "C5": ("10n_16V","C_0805",10,16),
    "R1": ("47k_1206","SMD_1206",47000,0),
    "R2": ("120R_1pct","R_0805",120,0),
    "R3": ("180k_1pct","R_0805",180000,0),
    "R4": ("10k_1pct","R_0805",10000,0),
}
EXTERNAL = {"J1","J9","F0","F1","F2"}


def parameter(text, name, units):
    factor = {"k":1000, "M":1000000, "u":1000, "μ":1000, "µ":1000, "n":1, "p":.001, "":1}
    pattern = r"(?:^|[;；])\s*"+re.escape(name)+r"\s*[:：]\s*±?\s*(\d+(?:\.\d+)?)\s*([kMunpµμ]?)"+units+r"\s*(?:[;；]|$)"
    match=re.search(pattern,text)
    if not match:
        return None
    return float(match.group(1))*factor[match.group(2)]


def review_part(ref, name, package, model):
    # 只有候选料才读取电气证据。纯外形模型不参与选料。
    if ref in EXTERNAL:
        return "external","外接线束或保险，独立复核"
    if not model or not model.get("supplier_match",True):
        return "unverified","只有外形占位或缺少候选，不可采购"
    if not re.fullmatch(r"C\d+",model.get("Supplier Part","")) or not model.get("Manufacturer Part"):
        return "unverified","缺少商城编号或制造商型号"
    if ref not in PASSIVES:
        return "manual","非阻容件，需核对极性、封装和工作范围"
    expected_name, footprint, target, min_v=PASSIVES[ref]
    if expected_name!=name or footprint!=package:
        return "conflict","设计标值或板上封装发生变化"
    package_size=footprint[-4:]
    evidence=model.get("evidence") or ""
    library=model.get("library_package","")
    if not library or not evidence:
        return "unverified","缺少库封装或参数证据"
    if not re.search(r"(?<!\d)"+package_size+r"(?!\d)",library):
        return "conflict","库封装与板上尺寸不一致"
    if ref.startswith("C"):
        value=parameter(evidence,"容值","F")
        rating=parameter(evidence,"额定电压","V")
        if value is None or rating is None:
            return "unverified","电容量或额定电压缺失"
        if value!=target or rating<min_v:
            return "conflict",f"需要 {target} nF、耐压至少 {min_v} V"
        return "candidate",f"{value:g} nF / {rating:g} V / {package_size}，复核偏压与温升"
    value=parameter(evidence,"阻值","Ω")
    precision=parameter(evidence,"精度","%")
    if value is None or precision is None:
        return "unverified","阻值或公差缺失"
    if value!=target or precision>1:
        return "conflict",f"需要 {target} Ω、公差不超过 1%"
    return "candidate",f"{value:g} Ω / {precision:g}% / {package_size}，复核功耗"


def audit_materials(folder,bom):
    models=load(folder/"models.json")
    check=review_part
    if load(folder/"design.json").get("revision")=="D":
        from parts_d import review as check
    rows=[]
    for item in bom:
        for ref in item["Designator"].split(","):
            ref=ref.strip()
            model=models.get(ref,{})
            status,reason=check(ref,item["Comment"],item["Footprint"],model)
            rows.append({"ref":ref,"item":item["Comment"],"footprint":item["Footprint"],
                         "status":status,"note":reason,
                         "lcsc":model.get("Supplier Part","") if model.get("supplier_match",True) else ""})
    rows.sort(key=lambda r:r["ref"])
    counts={key:sum(1 for r in rows if r["status"]==key)
            for key in ("candidate","manual","unverified","external","conflict")}
    save(folder/"material_review.json",dict(counts=counts,hardware_released=False,rows=rows))
    with (folder/"material_review.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["位号","设计标值","焊盘封装","检查结果","说明","候选编号"])
        for row in rows:
            writer.writerow(row.values())
    if counts["conflict"]:
        raise ValueError("存在规格冲突 "+", ".join(r["ref"] for r in rows if r["status"]=="conflict"))
    return counts
