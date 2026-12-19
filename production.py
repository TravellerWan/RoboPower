"""RoboPower 生产工艺清单。

默认工艺是嘉立创 SMT 加手焊和外接线束混装。该模块只生成工艺分组和风险提示，
不代表嘉立创已经接受某个位号的贴装，也不代表连接器、功率器件和线束已经通过实物验证。
"""
import csv
from collections import defaultdict

from robopower import load, save


PROFILES = {
    "jlc_smt_mixed": "嘉立创 SMT + 手焊/外接混装",
    "hand_assembly": "手工装配为主",
    "smt_only": "SMT 优先，手工件仍需人工复核",
}

EXTERNAL = {"J1", "J9", "F0", "F1", "F2", "F7"}
HAND_THT = {"Q1", "Q2", "U1", "C2", "JP1", "J2", "J3", "J4", "J7", "J8", "J10"}
SMT_PREFERRED = {"R", "C", "D", "U"}
HAND_SOLDER_RISK = {"Q1", "Q2", "U1", "C2", "J3", "J4", "J8", "J10"}
POWER_REFS = {"J1", "J3", "J4", "J9", "F0", "F1", "F2", "F7", "Q1", "Q2", "R8"}


def _item_map(design):
    values = {}
    for item, refs in design.get("bom", {}).items():
        for ref in refs:
            values[ref] = item
    return values


def classify(ref, profile="jlc_smt_mixed", manual_refs=(), smt_refs=()):
    if profile not in PROFILES:
        raise ValueError("未知生产工艺 " + str(profile))
    if ref in EXTERNAL or ref in {"F3", "F4"}:
        return "external_harness", "外接线束或保险位，单独列入装配清单"
    if ref in manual_refs:
        return "hand_override", "按配置改为手工装配，适用于简单、昂贵或需留在手边的器件"
    if ref in smt_refs:
        return "jlc_smt_override", "按配置强制进入嘉立创 SMT，需核对封装、贴装限制和回流工艺"
    if ref in HAND_THT or ref in {"J5", "J6"}:
        return "hand_tht", "直插或功率件，人工插装与焊接，先检查孔径和机械应力"
    if profile == "hand_assembly":
        return "hand_override", "手焊方案，细间距与散热焊盘需核对焊接条件"
    if ref == "R8":
        return "jlc_smt_manual_review", "大功率采样电阻可贴装，但焊盘、回流曲线和铜箔散热需单独确认"
    if ref[:1] in SMT_PREFERRED:
        return "jlc_smt", "贴片候选，按嘉立创封装库和贴片限制复核"
    return "manual_review", "未归入自动贴装，必须人工确认"


def build_production_report(folder, profile=None):
    design = load(folder / "design.json")
    models_path = folder / "models.json"
    models = load(models_path) if models_path.exists() else {}
    config = design.get("config", {})
    assembly = config.get("assembly", {})
    if not isinstance(assembly, dict):
        raise ValueError("assembly 必须是对象")
    profile = profile or assembly.get("profile") or config.get("assembly_profile", "jlc_smt_mixed")
    if profile not in PROFILES:
        raise ValueError("未知生产工艺 " + str(profile))
    values = _item_map(design)
    manual_refs = set(assembly.get("manual_refs", []))
    smt_refs = set(assembly.get("smt_refs", []))
    if not manual_refs.issubset(values) or not smt_refs.issubset(values):
        raise ValueError("assembly 覆盖清单含有未知位号")
    if (manual_refs | smt_refs) & (EXTERNAL | {"F3", "F4"}):
        raise ValueError("外接线束与保险位不能作为板上元件分单")
    if manual_refs & smt_refs:
        raise ValueError("同一位号不能同时进入手工和 SMT 覆盖清单")
    rows = []
    grouped = defaultdict(list)
    def ref_key(value):
        return (value[0], 0, int(value[1:])) if value[1:].isdigit() else (value, 1, 0)

    for ref in sorted(design.get("pins", {}), key=ref_key):
        method, note = classify(ref, profile, manual_refs, smt_refs)
        model = models.get(ref, {})
        risk = []
        if ref in POWER_REFS or ref in {"J5","J6","F3","F4"}:
            risk.append("载流和温升须实测")
        if ref in HAND_SOLDER_RISK or ref in {"J5","J6"}:
            risk.append("人工焊接/应力释放")
        if ref.startswith("J") and ref not in EXTERNAL:
            risk.append("装配方向和插拔空间须核对")
        if method == "external_harness":
            risk.append("禁止杜邦线，使用锁扣线束")
        if method == "jlc_smt_manual_review":
            risk.append("贴片可行性需向 SMT 工艺确认")
        row = dict(ref=ref, item=values.get(ref, ""), package=model.get("library_package", ""),
                   method=method, profile=PROFILES[profile], note=note, risks=risk,
                   supplier_part=model.get("Supplier Part", ""),
                   manufacturer_part=model.get("Manufacturer Part", ""))
        rows.append(row)
        grouped[method].append(ref)
    warnings = [
        "SMT 清单只覆盖适合回流的贴片候选，TO-220、直插模块、端子、外接保险和线束均需人工处理",
        "高电流焊盘必须先做焊接工艺和温升验证，不能用贴片状态推导载流额定值",
        "连接器替换必须保持逻辑脚序和防呆方向，电源与 CAN 主干禁止使用杜邦线",
        "昂贵、难焊或型号未锁定的器件留在手焊/人工复核清单，不自动写入采购结论",
    ]
    report = dict(version=1, profile=profile, profile_title=PROFILES[profile],
                  hardware_released=False, rows=rows,
                  overrides={"manual_refs": sorted(manual_refs), "smt_refs": sorted(smt_refs)},
                  counts={k: len(v) for k, v in sorted(grouped.items())},
                  smt_refs=grouped.get("jlc_smt", []) + grouped.get("jlc_smt_manual_review", [])
                           + grouped.get("jlc_smt_override", []),
                  hand_refs=grouped.get("hand_tht", []) + grouped.get("manual_review", [])
                            + grouped.get("hand_override", []),
                  external_refs=grouped.get("external_harness", []), warnings=warnings)
    return report


def write_production_files(folder, report):
    save(folder / "production_review.json", report)
    headers = ["位号", "设计标值", "封装", "工艺", "生产配置", "说明", "风险", "候选编号", "制造商型号"]
    rows = [[r["ref"], r["item"], r["package"], r["method"], r["profile"], r["note"],
             "；".join(r["risks"]), r["supplier_part"], r["manufacturer_part"]]
            for r in report["rows"]]
    for filename, methods in (("smt_bom.csv", {"jlc_smt", "jlc_smt_manual_review", "jlc_smt_override"}),
                              ("hand_assembly.csv", {"hand_tht", "manual_review", "hand_override"}),
                              ("external_harness.csv", {"external_harness"}),
                              ("production_review.csv", None)):
        selected = rows if methods is None else [row for row, rec in zip(rows, report["rows"])
                                                  if rec["method"] in methods]
        with (folder / filename).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(selected)
