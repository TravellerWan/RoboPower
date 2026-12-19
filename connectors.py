"""RoboPower 接口族与可替换连接器检查。

这里描述的是逻辑脚位到物理接口的约束，不把未核对的商城型号写成已选料。
电源和 CAN 正式线束禁止使用杜邦线。板上接口和设备侧接口可以分别选择，
工具会保持逻辑脚序并生成替换差异。
"""
from copy import deepcopy


ROLE_PINS = {
    "battery": ("RAW", "GND"),
    "motor": ("VCC", "GND", "CAN_L", "CAN_H"),
    "can_in": ("CAN_H", "CAN_L", "GND"),
    "motor_io": ("EN_IN", "FAULT_N", "GND"),
    "control_5v": ("CTRL5", "GND"),
    "adc": ("ADC_OUT", "GND"),
    "brake": ("VBUS", "GND"),
}


CONNECTOR_FAMILIES = {
    "XT60_BOARD_WIRE": dict(
        title="XT60 板侧短引线焊线位",
        kind="field_wire",
        locking=True,
        pitch_mm=None,
        pins=("RAW", "GND"),
        no_dupont=True,
        current_screen_a=10.0,
        notes="板侧保持短引线和极性标识，电池近端仍须有保险与防呆",
    ),
    "XT60_FIELD": dict(
        title="XT60 电池外接线束",
        kind="field_wire",
        locking=True,
        pitch_mm=None,
        pins=("RAW", "GND"),
        no_dupont=True,
        current_screen_a=10.0,
        notes="板侧用带护套短引线，极性和上游保险须逐件核对",
    ),
    "AMASS_XT30_2P2_FIELD": dict(
        title="Amass XT30(2+2) 电机外接线束",
        kind="field_wire",
        locking=True,
        pitch_mm=None,
        pins=("VCC", "GND", "CAN_L", "CAN_H"),
        power_contacts=("VCC", "GND"),
        signal_contacts=("CAN_L", "CAN_H"),
        no_dupont=True,
        current_screen_a=6.0,
        notes="2 个电源触点加 2 个信号触点，实际接头脚序必须按电机实物逐针核对",
    ),
    "DC_WIRE_PAIR_FIELD": dict(
        title="双线外接制动吸收接口",
        kind="field_wire",
        locking=True,
        pitch_mm=None,
        pins=("VBUS", "GND"),
        no_dupont=True,
        current_screen_a=6.0,
        notes="仅作为外部制动吸收器端口，不能用 TVS 或板上电容替代吸收器",
    ),
    "KF128_4P_5.08_BOARD": dict(
        title="KF128 4P 5.08 mm 板端端子",
        kind="board_terminal",
        locking=True,
        pitch_mm=5.08,
        pins=("VCC", "GND", "CAN_L", "CAN_H"),
        no_dupont=True,
        current_screen_a=6.0,
        notes="可更换插拔端子，板端保留 4 针逻辑脚序",
    ),
    "KF128_3P_5.08_BOARD": dict(
        title="KF128 3P 5.08 mm 板端端子",
        kind="board_terminal",
        locking=True,
        pitch_mm=5.08,
        pins=("CAN_H", "CAN_L", "GND"),
        no_dupont=True,
        current_screen_a=1.0,
        notes="CAN 输入使用锁扣直插端子，信号和参考地同一插头",
    ),
    "KF128_2P_5.08_BOARD": dict(
        title="KF128 2P 5.08 mm 板端端子",
        kind="board_terminal",
        locking=True,
        pitch_mm=5.08,
        pins=("CTRL5", "GND"),
        no_dupont=True,
        current_screen_a=1.0,
        notes="控制板供电接口，带锁扣并预留应力释放",
    ),
    "KF128_2P_ADC_5.08_BOARD": dict(
        title="KF128 2P 5.08 mm 板端采样端子",
        kind="board_terminal",
        locking=True,
        pitch_mm=5.08,
        pins=("ADC_OUT", "GND"),
        no_dupont=True,
        current_screen_a=0.1,
        notes="ADC 采样接口，必须与控制板输入保护和掉电状态一起核对",
    ),
    "JST_XH_3P_2.5_LOCK": dict(
        title="JST-XH 3P 2.5 mm 锁扣信号线",
        kind="board_header",
        locking=True,
        pitch_mm=2.5,
        pins=("CAN_H", "CAN_L", "GND"),
        no_dupont=True,
        current_screen_a=1.0,
        notes="常用、易压接，CAN 线建议使用双绞线并在入口做应力释放",
    ),
    "JST_XH_3P_CONTROL_LOCK": dict(
        title="JST-XH 3P 2.5 mm 锁扣控制线",
        kind="board_header",
        locking=True,
        pitch_mm=2.5,
        pins=("EN_IN", "FAULT_N", "GND"),
        no_dupont=True,
        current_screen_a=0.1,
        notes="使能、故障和参考地接口，默认下拉并保留外部锁存",
    ),
    "JST_XH_2P_2.5_LOCK": dict(
        title="JST-XH 2P 2.5 mm 锁扣信号线",
        kind="board_header",
        locking=True,
        pitch_mm=2.5,
        pins=("CTRL5", "GND"),
        no_dupont=True,
        current_screen_a=1.0,
        notes="低压控制和采样接口，禁止把它当作电机电源接口",
    ),
    "JST_XH_2P_ADC_LOCK": dict(
        title="JST-XH 2P 2.5 mm 锁扣采样线",
        kind="board_header",
        locking=True,
        pitch_mm=2.5,
        pins=("ADC_OUT", "GND"),
        no_dupont=True,
        current_screen_a=0.1,
        notes="ADC 采样接口，外部控制板需确认输入保护和掉电反灌",
    ),
    "DUPONT_2P54": dict(
        title="2.54 mm 杜邦线",
        kind="debug_only",
        locking=False,
        pitch_mm=2.54,
        pins=(),
        no_dupont=False,
        current_screen_a=0.2,
        notes="仅允许调试台临时使用，禁止用于电池、电机、CAN 主干和制动端口",
    ),
}


SIGNAL_ROLES = {"control_5v": "J8", "motor_io": "J10", "adc": "J7"}
COMPACT_FAMILIES = {role: f"XH_{role.upper()}_BOARD" for role in SIGNAL_ROLES}
for _role, _name in COMPACT_FAMILIES.items():
    CONNECTOR_FAMILIES[_name] = dict(
        title=f"XH {len(ROLE_PINS[_role])}P 2.50 mm 直立板座候选", kind="board_terminal",
        locking=True, pitch_mm=2.50, pins=ROLE_PINS[_role], no_dupont=True,
        notes="需核实直立方向、定位筋、插拔保持力、针脚和孔径。无已绑定 3D 模型。")


DEFAULT_CONNECTOR_PLAN = {
    "battery": {"board_family": "XT60_BOARD_WIRE", "field_family": "XT60_FIELD"},
    "motor": {"board_family": "KF128_4P_5.08_BOARD", "field_family": "AMASS_XT30_2P2_FIELD"},
    "can_in": {"board_family": "KF128_3P_5.08_BOARD", "field_family": "JST_XH_3P_2.5_LOCK"},
    "motor_io": {"board_family": "TH_508_3P", "field_family": "JST_XH_3P_CONTROL_LOCK"},
    "control_5v": {"board_family": "KF128_2P_5.08_BOARD", "field_family": "JST_XH_2P_2.5_LOCK"},
    "adc": {"board_family": "KF128_2P_ADC_5.08_BOARD", "field_family": "JST_XH_2P_ADC_LOCK"},
    "brake": {"board_family": "DC_WIRE_PAIR_FIELD", "field_family": "DC_WIRE_PAIR_FIELD"},
}


def _family(name):
    if not isinstance(name, str):
        raise ValueError("连接器名称需要填写文字")
    if name == "TH_508_3P":
        return dict(title="通用 3P 5.08 mm 板端端子", kind="board_terminal", locking=True,
                    pitch_mm=5.08, pins=ROLE_PINS["motor_io"], no_dupont=True,
                    current_screen_a=1.0, notes="兼容现有 Rev D 原生工程封装")
    if name not in CONNECTOR_FAMILIES:
        raise ValueError("未知连接器族 " + str(name))
    return CONNECTOR_FAMILIES[name]


def validate_family(name, role, side):
    family = _family(name)
    wanted = ROLE_PINS[role]
    pins = tuple(family.get("pins", ()))
    if side not in ("board", "field"):
        raise ValueError("接口侧必须是 board 或 field")
    if name in COMPACT_FAMILIES.values() and side != "board":
        raise ValueError("2.50 mm 板座仅可用于板端")
    if pins and pins != wanted:
        raise ValueError(f"{role} 的 {name} 脚位与逻辑脚位不一致")
    if role in ("battery", "motor", "brake") and not family.get("no_dupont", False):
        raise ValueError(f"{role} 禁止杜邦线")
    if role in ("motor", "can_in", "motor_io") and not family.get("locking", False):
        raise ValueError(f"{role} 需要带锁扣或可靠固定的接口")
    return family


def connector_plan(spec):
    raw = spec.get("connector_plan", {})
    if not isinstance(raw, dict):
        raise ValueError("connector_plan 必须是对象")
    plan = deepcopy(DEFAULT_CONNECTOR_PLAN)
    for role, item in raw.items():
        if role not in ROLE_PINS:
            raise ValueError("未知接口角色 " + str(role))
        if not isinstance(item, dict):
            raise ValueError(role + " 接口配置必须是对象")
        if set(item) - {"field_family", "board_family"}:
            raise ValueError(role + " 包含未知接口配置")
        plan[role].update(item)
    rows = []
    warnings = []
    for role, pins in ROLE_PINS.items():
        item = plan[role]
        board = item.get("board_family")
        field = item.get("field_family")
        if not board or not field:
            raise ValueError(role + " 缺少 board_family 或 field_family")
        board_info = validate_family(board, role, "board")
        field_info = validate_family(field, role, "field")
        for side, name, info in (("board", board, board_info), ("field", field, field_info)):
            rows.append(dict(role=role, side=side, family=name, title=info["title"],
                             kind=info["kind"], pitch_mm=info.get("pitch_mm"),
                             locking=info.get("locking", False), pins=list(pins),
                             no_dupont=info.get("no_dupont", False),
                             notes=info.get("notes", "")))
        if board != field:
            warnings.append(f"{role} 板端 {board} 与设备端 {field} 之间需要固定脚序的转接线束")
        if role == "motor" and field == "AMASS_XT30_2P2_FIELD":
            warnings.append("电机 2+2 插头的正负电源和 CAN 高低线必须按实物逐针核对，不能只按颜色判断")
    return dict(version=1, roles=plan, rows=rows, warnings=warnings,
                policy={"forbidden": ["battery", "motor", "can_in", "brake"],
                        "debug_only_family": "DUPONT_2P54"})


def connector_change_report(before, after):
    before = before or {}
    after = after or {}
    changes = []
    for role in sorted(set(before.get("roles", {})) | set(after.get("roles", {}))):
        old = before.get("roles", {}).get(role, {})
        new = after.get("roles", {}).get(role, {})
        if old != new:
            changes.append(dict(role=role,
                                before={k: old.get(k) for k in ("board_family", "field_family")},
                                after={k: new.get(k) for k in ("board_family", "field_family")},
                                pins=list(ROLE_PINS.get(role, ())),
                                pin_count=len(ROLE_PINS.get(role, ())),
                                logical_pin_order=list(ROLE_PINS.get(role, ())),
                                requires_manual_review=True))
    return dict(changed=bool(changes), changes=changes,
                note="替换只在逻辑脚数、脚序、安装方向、额定值和线束应力释放均复核后才可落板")


def write_connector_files(folder, plan, change=None):
    import csv
    from robopower import save

    save(folder / "connector_plan.json", plan)
    if change is not None:
        save(folder / "connector_change.json", change)
    with (folder / "connector_plan.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["角色", "侧", "接口族", "类型", "脚序", "间距(mm)", "带锁扣", "禁止杜邦", "说明"])
        for row in plan["rows"]:
            writer.writerow([row["role"], row["side"], row["family"], row["kind"],
                             " ".join(row["pins"]), row["pitch_mm"] or "", row["locking"],
                             row["no_dupont"], row["notes"]])
