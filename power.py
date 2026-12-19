"""宽压控制电源及母线保护样例，所有电流门槛都须按实测确定。"""


# 单个电池包供电。预留值只用于方案筛查，不控制硬件。
PACK = {"series": 7, "capacity_ah": 3, "budget_a": 10, "connector": "XT60-F"}
AUX_INPUT_RESERVE_A = 0.5
HEADROOM_A = 1.5


def pack_review(data, limits):
    pack = data.get("battery", PACK)
    if pack != PACK:
        raise ValueError("此模板仅支持 7S 3 Ah 10 A 电池端 XT60-F，禁止自动放宽预算")
    total = pack["budget_a"] - AUX_INPUT_RESERVE_A - HEADROOM_A
    count = data["branches"]
    for field, label in (("branch_dc_a", "持续"), ("branch_peak_a", "峰值")):
        value = limits.get(field)
        if value is not None and value * count > total:
            raise ValueError(f"电机{label}母线电流 {value * count:g} A 超出整板电机预算 {total:g} A，"
                             f"{count} 路等分每路最多 {total/count:g} A，未核实短时超载能力")
    return dict(battery=dict(pack), input_lead="XT60-M", aux_input_reserve_a=AUX_INPUT_RESERVE_A,
                headroom_a=HEADROOM_A, motor_budget_a=total, per_branch_budget_a=total/count,
                bms_continuous_verified=False, load_data_complete=all(
                    limits.get(k) is not None for k in ("branch_dc_a","branch_peak_a","control_5v_a")),
                hardware_current_limit_verified=False)


def add_power(add, note):
    note("02    REVERSE  /  SURGE",390,80,13)
    note("05    CONTROL  /  5 V",1450,80,13)
    note("06    CAN  /  TRANSIENTS",1810,80,13)
    def branch(ref, part, pins, nets, col, row):
        add(ref,part,pins.split(),nets.split(),(525 if col == 0 else 1240+360*col),175+row*125)
    branch("F0","MAIN_DC_TBD","IN OUT","RAW FUSED",0,0)
    branch("Q1","PMOS_80V_TBD","G D S","GATE FUSED VBUS",0,1)
    branch("R1","47k_1206","1 2","GATE GND",0,2)
    branch("D1","ZENER_12V","K A","VBUS GATE",0,3)
    branch("D2","TVS_33V_BI","1 2","VBUS GND",0,4)
    branch("J9","BRAKE_PORT","BUS RET","VBUS GND",0,5)
    branch("C2","BULK_63V_TBD","+ -","VBUS GND",0,6)
    branch("F7","T1.25A_DC_CAND","IN OUT","VBUS AUX_IN",1,0)
    branch("C3","4u7_100V","1 2","AUX_IN GND",1,1)
    branch("U1","TSR_1-4850WI","VIN GND VOUT","AUX_IN GND BUCK5",1,2)
    branch("C4","10u_16V","1 2","BUCK5 GND",1,3)
    branch("F8","PTC_5V_TBD","IN OUT","BUCK5 CTRL5",1,4)
    branch("J8","CTRL_OUT","5V RET","CTRL5 GND",1,5)
    branch("D3","CAN_ESD_BI","H L GND","CAN_H CAN_L GND",2,0)
    branch("JP1","END_ONLY","1 2","CAN_H TERM",2,1)
    branch("R2","120R_1pct","1 2","TERM CAN_L",2,2)
    branch("R3","180k_1pct","1 2","VBUS VSENSE",2,3)
    branch("R4","10k_1pct","1 2","VSENSE GND",2,4)
    branch("C5","10n_16V","1 2","VSENSE GND",2,5)
    branch("J7","ADC_3V3","ADC REF","VSENSE GND",2,6)
    for row,line in enumerate(["CAN  1 Mbps     /     JP1 OPEN by default",
                               "Two 120 ohm ends only. Short drops.",
                               "J9 needs an external brake clamp.",
                               "No hot plug. Precharge upstream.",
                               "Current and fault ratings pending.",
                               "RS02 operation below 24 V unverified."],3):
        note(line,30,575+(row-3)*45,11)


def requirements(data):
    limits = data.get("loads",{})
    if not isinstance(limits,dict):
        raise ValueError("loads 应为对象")
    issues = []
    if data["voltage"]<24:
        issues.append("低于 RS02 已知 24 V 下限，禁止据此认定电机可用")
    for item in ("branch_dc_a","branch_peak_a","peak_ms","control_5v_a","fault_a","regen_j"):
        value=limits.get(item)
        if value is None:
            issues.append(item+" 未提供")
        elif type(value) not in (int,float) or not 0<value<1e9:
            raise ValueError(item+" 必须是正有限数")
    if (limits.get("control_5v_a") or 0)>1:
        raise ValueError("5 V 负载超出候选模块 1 A 标称值")
    if limits.get("branch_dc_a") and limits.get("branch_peak_a") and limits["branch_dc_a"]>limits["branch_peak_a"]:
        raise ValueError("峰值电流不能小于连续值")
    amps=limits.get("branch_dc_a")
    peak=limits.get("branch_peak_a")
    budget=pack_review(data,limits)
    issues.extend(["确认电池端 XT60 母头与板侧公头引线极性，核实 BMS 持续、峰值和充电规格",
                   "核实 5 V 支路电池侧预留及启动浪涌，预算检查不提供实际限流",
                   "核对反接管 VDS、VGS、SOA、I²R、热阻及预充",
                   "总支路保险分断与选择性、线规、连接器、双向载流和温升未核实",
                   "核对 TVS 箝位曲线、脉冲能量与制动泄放路径",
                   "CAN 线序、两端终端、共模、误码和示波器波形未测"])
    return dict(released=False, current_budget=budget, pack_series=7, assumed_max_cell_v=4.2,
                input_v=data["voltage"], adc_nominal_v=round(data["voltage"]/19,4),
                motor_voltage_in_range=data["voltage"]>=24,
                startup_policy="欠压、通信丢失或故障后禁止自动使能，须确认母线稳定、机械支撑与人工复位",
                 motor_dc_sum_a=amps*data["branches"] if amps else None,
                motor_peak_sum_a=peak*data["branches"] if peak else None, open_items=issues)
