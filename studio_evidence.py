"""工作台只传递复核需要的公开器件字段和 PCB 记录。"""
import base64
import json
from pathlib import Path

from parts_d import CAPACITORS, RESISTORS, fields

ROOT = Path(__file__).resolve().parent


def review_data():
    """规格来自独立设计常量。候选证据来自保存的库资料，未知字段留空。"""
    examples = ROOT / "examples"
    models = json.loads((examples / "rev_d_models.json").read_text(encoding="utf8"))
    catalog = {}
    for row in models.values():
        key = row.get("Supplier Part")
        if not key or not row.get("supplier_match", True):
            continue
        evidence = fields(row.get("evidence", ""))
        evidence["封装"] = row.get("library_package", "")
        item = dict(code=key, mpn=row.get("Manufacturer Part", ""), fields=evidence)
        if key in catalog and catalog[key] != item:
            raise ValueError("同一料号的属性有冲突 " + key)
        catalog[key] = item
    specs = {}
    for ref, (_, fp, nf, volts, dielectric) in CAPACITORS.items():
        specs[ref] = {"容值": f"{nf/1000:g}uF" if nf >= 1000 else f"{nf:g}nF",
                      "额定电压": f"{volts:g}V", "精度": "±20%" if ref == "C2" else "±10%"}
        if dielectric:
            specs[ref].update({"封装": fp.replace("_", ""), "温度系数": dielectric})
    for ref, (_, ohms) in RESISTORS.items():
        value = f"{ohms/1000:g}kΩ" if ohms >= 1000 else f"{ohms:g}Ω" if ohms >= 1 else f"{ohms*1000:g}mΩ"
        specs[ref] = {"阻值": value, "精度": "±1%", "封装": "R2512" if ref == "R8" else "R0805",
                      "功率": "2W" if ref == "R8" else "125mW"}
    validation = ROOT / "docs" / "validation"
    pictures = {tag: [base64.b64encode((validation / f"{tag.lower()}_tap_{cut}.png").read_bytes()).decode("ascii")
                      for cut in range(3)] for tag in ("D3", "D3K2")}
    return dict(catalog=list(catalog.values()), specs=specs, pictures=pictures,
                layout=json.loads((validation / "d3k2_layout.json").read_text(encoding="utf8")),
                fault=json.loads((validation / "d3k2_fault.json").read_text(encoding="utf8")),
                cut=json.loads((validation / "d3k2_cut.json").read_text(encoding="utf8")),
                harness=json.loads((examples / "harness.json").read_text(encoding="utf8")),
                flipped=(examples / "can_flipped.csv").read_text(encoding="utf8"),
                conflict=(examples / "bom_conflict.csv").read_text(encoding="utf8"))


def review_board(folder):
    """仅用于本工具刚生成的工程。去除大块铺铜、显示设置和符号，提高页面加载速度。"""
    pcb, = (folder / "project").rglob("*.epcb2")
    lines = []
    scope = ""
    for line in pcb.read_text(encoding="utf-8-sig").splitlines():
        head, body = line.removesuffix("|").split("||", 1)
        kind = json.loads(head)["type"]
        if kind == "DOCHEAD":
            scope = json.loads(body)["docType"]
        if scope == "PCB" and kind in {"DOCHEAD", "COMPONENT", "ATTR", "PAD_NET", "LINE", "VIA", "PAD", "POLY"}:
            if kind == "ATTR" and json.loads(body)["key"] not in {
                    "Designator", "Name", "Footprint", "Supplier Part", "Manufacturer Part", "Value"}:
                continue
            if kind == "LINE" and json.loads(body)["layerId"] not in {1, 2}:
                continue
            lines.append(line)
        elif scope == "FOOTPRINT" and kind in {"DOCHEAD", "META", "PAD"}:
            lines.append(line)
    return "\n".join(lines)
