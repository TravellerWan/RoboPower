"""双路分电评审板的独立接线约束。只读专业版导出的 Protel2 网表。"""
import argparse
import hashlib
import json
import re
from pathlib import Path


# 固定双路评审版的预期连接，按电源路径和接口功能编写，不读取生成器设计字典。
CONTRACT = {
    "RAW": "J1-1 F0-1",
    "FUSED": "F0-2 Q1-2",
    "GATE": "Q1-1 R1-1 D1-2",
    "VBUS": "Q1-3 D1-1 D2-1 C1-1 C2-1 F1-1 F2-1 F7-1 R3-1 J9-1",
    "PWR_1": "F1-2 J3-1",
    "PWR_2": "F2-2 J4-1",
    "AUX_IN": "F7-2 C3-1 U1-1",
    "BUCK5": "U1-3 C4-1 F8-1",
    "CTRL5": "F8-2 J8-1",
    "VSENSE": "R3-2 R4-1 C5-1 J7-1",
    "CAN_H": "J2-1 J3-4 J4-4 D3-1 JP1-1",
    "CAN_L": "J2-2 J3-3 J4-3 D3-2 R2-2",
    "TERM": "JP1-2 R2-1",
    "GND": "J1-2 J2-3 J3-2 J4-2 J7-2 J8-2 J9-2 R1-2 R4-2 D2-2 D3-3 U1-2 C1-2 C2-2 C3-2 C4-2 C5-2",
}


def read_connections(text):
    """禁止重名网络、重复引脚和残缺的网络块。"""
    active = False
    nets = {}
    pins = {}
    name = None
    for line in text.splitlines():
        row = line.strip()
        if not row:
            continue
        if row == "(":
            if active:
                raise ValueError("网络块嵌套")
            active = True
            name = None
        elif row == ")":
            if not active or not name or not nets[name]:
                raise ValueError("空网络或意外结束")
            active = False
        elif active and name is None:
            name = row
            if name in nets:
                raise ValueError(f"重名网络 {name}")
            nets[name] = []
        elif active:
            pin = row.split()[0]
            if not re.fullmatch(r"[A-Za-z]+\d+-\d+",pin):
                raise ValueError(f"无法解析端子 {pin}")
            if pin in pins:
                raise ValueError(f"重复端子 {pin}，涉及 {pins[pin]} 和 {name}")
            pins[pin] = name
            nets[name].append(pin)
    if active or not nets:
        raise ValueError("缺少完整网络块")
    return pins


def compare(text):
    actual = read_connections(text)
    expected = {pin: net for net, group in CONTRACT.items() for pin in group.split()}
    return [f"{pin} 预期 {expected.get(pin, '无此脚')}，实际 {actual.get(pin, '未连接')}"
            for pin in sorted(actual.keys() | expected.keys()) if actual.get(pin) != expected.get(pin)]


def audit_pair(sch, pcb):
    result = {"scope":"RoboPower dual Rev B/C", "physical_harness_checked":False,
              "hardware_released":False, "files":{}}
    for name, content in (("sch_net", sch), ("pcb_net", pcb)):
        try:
            errors = compare(content)
        except ValueError as exc:
            errors = [str(exc)]
        result["files"][name] = {"errors":errors}
    result["passed"] = all(not item["errors"] for item in result["files"].values())
    result["net_count"] = len(CONTRACT)
    result["pin_count"] = sum(len(v.split()) for v in CONTRACT.values())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    raw = [(args.folder / (key+".net")).read_bytes() for key in ("sch_net","pcb_net")]
    report = audit_pair(*(data.decode("utf-8-sig") for data in raw))
    for item, data in zip(report["files"].values(), raw):
        item["sha256"] = hashlib.sha256(data).hexdigest()
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
