"""Rev D 电压和电流公差筛查。参数来自厂家规定条件，不能外推为实测保护等级。"""
from itertools import product
from power import pack_review


R_TOP, R_MIDDLE, R_LOW = 649000, 3000, 10000
R_SHUNT = .008
R_TOLERANCE = .01
C_MOTOR_UF = 220.1
C_RAMP_NF = 47
AUX_VF_SCREEN = .79
MAX_CELL = 4.2
MAX_INPUT = 29.4
MOTOR_MIN = 24.0
# 4.5 A 是保护器件和当前验证的保守筛查线。板内铜箔另设更高的布线试算工况，
# 两者不能混为实物连续额定电流。
MOTOR_SCREEN_A = 4.5
MOTOR_ROUTE_TARGET_A = 6.0
AUX_ROUTE_TARGET_A = .8


def span(items, nominal):
    return dict(low=round(min(items), 6), nominal=round(nominal, 6), high=round(max(items), 6))


def thresholds():
    """按 LTC4368 Rev.C 页 3–4 枚举阻值、比较器、漏电流、迟滞端点。"""
    samples = {k: [] for k in ("uv_off_v", "uv_recover_v", "ov_off_v", "ov_recover_v")}
    # R5 顶端在 FUSED，R6 接 UV 与 OV，R7 下端接地。两个漏电流按流入芯片定义。
    for a, b, c, d, e, f, g in product((-1, 1), repeat=7):
        top = R_TOP * (1+a*R_TOLERANCE)
        mid = R_MIDDLE * (1+b*R_TOLERANCE)
        low = R_LOW * (1+c*R_TOLERANCE)
        threshold = .5 + .0075*d
        hysteresis = .020 if e < 0 else .032
        leak_uv, leak_ov = f*10e-9, g*10e-9
        for key, uv in (("uv_off_v", threshold), ("uv_recover_v", threshold+hysteresis)):
            i_mid = (uv + low*leak_ov)/(mid+low)
            samples[key].append(uv + top*(i_mid+leak_uv))
        for key, ov in (("ov_off_v", threshold), ("ov_recover_v", threshold-hysteresis)):
            i_mid = ov/low + leak_ov
            samples[key].append(ov + mid*i_mid + top*(i_mid+leak_uv))
    total = R_TOP + R_MIDDLE + R_LOW
    uv_gain = total/(R_MIDDLE+R_LOW)
    ov_gain = total/R_LOW
    nominal = (.5*uv_gain, .525*uv_gain, .5*ov_gain, .475*ov_gain)
    return {k: span(vals, typ) for (k, vals), typ in zip(samples.items(), nominal)}


def trips():
    """各条件独立处理。反向阈值取绝对值，零输出仅对应数据表 12 V 测试点。"""
    result = {}
    for key, mv, typical in (("forward_a", (40, 60), 50), ("reverse_abs_a", (1, 5), 3),
                             ("vin12_vout0_only_a", (30, 70), 50)):
        vals = [v*.001/(R_SHUNT*(1+t*R_TOLERANCE)) for v, t in product(mv, (-1, 1))]
        result[key] = span(vals, typical*.001/R_SHUNT)
    return result


def auxiliary_limits():
    # TI 数据手册式 1 至 3。电阻单位为 kΩ，以下结果为 A。
    r=33.2
    return span([25.23/(r*1.01)**1.016,22.98/(r*.99)**.94],23.95/r**.977)


def adc_window(v):
    factors = [10000*(1+a*.01)/(180000*(1+b*.01)+10000*(1+a*.01))
               for a,b in product((-1,1), repeat=2)]
    return span([v*f for f in factors], v/19)


def energy_screen(extra_uf, regen_j):
    # 计算 C2、C1 从满充电压到 33 V 的理想储能差。屏蔽外接电容能量的乐观假设。
    v0, limit = MAX_INPUT, 33
    nominal = .5*C_MOTOR_UF*1e-6*(limit**2-v0**2)
    result = dict(start_v=v0, comparison_v=limit, onboard_nominal_uf=C_MOTOR_UF,
                  nominal_storage_j=round(nominal, 7), remote_capacitance_uf=extra_uf,
                  external_dump_required=True, battery_charge_permitted=False)
    if regen_j is not None:
        result.update(case_j=regen_j, excess_over_nominal_j=round(max(0.,regen_j-nominal),7),
                      min_ideal_total_uf=round(2e6*regen_j/(limit**2-v0**2),2))
    return result


def startup(extra_uf):
    # 手册图 7 的等效恒流充电近似。端点只对 12 V 测试条件和标称电容有效。
    c = C_MOTOR_UF+(extra_uf or 0)
    return dict(nominal_total_uf=round(c,4), includes_external_data=extra_uf is not None,
                capacitive_current_a=span([c*i/(1000*C_RAMP_NF) for i in (20,60)],
                                           c*35/(1000*C_RAMP_NF)),
                nominal_ramp_ms=round(MAX_INPUT*C_RAMP_NF/35,3),
                pass_fet_pair_energy_j=round(.5*c*1e-6*MAX_INPUT**2,6),
                soa_verified=False, inrush_verified=False)


def screen(data):
    if type(data.get("voltage")) not in (float,int) or not 20 <= data["voltage"] <= MAX_INPUT:
        raise ValueError("Rev D 仅接受 20–29.4 V 的 7S 控制电源输入")
    if type(data.get("branches")) is not int or data["branches"] not in (2,4):
        raise ValueError("需要两路或四路")
    loads = data.get("loads", {})
    fields = {"branch_dc_a", "branch_peak_a", "peak_ms", "control_5v_a", "fault_a", "regen_j",
              "external_cap_uf", "motor_path_drop_v"}
    if not isinstance(loads, dict) or set(loads)-fields:
        raise ValueError("负载字段缺乏定义，核对字段名和单位")
    for field, value in loads.items():
        if value is None:
            continue
        allow_zero = field in {"external_cap_uf", "motor_path_drop_v", "regen_j"}
        if (type(value) not in (int,float) or not 0 <= value < 1e9 or
                (value == 0 and not allow_zero)):
            raise ValueError(field+" 数值越界或缺少单位对应的有效数字")
    dc, peak = loads.get("branch_dc_a"), loads.get("branch_peak_a")
    if dc is not None and peak is not None and dc > peak:
        raise ValueError("支路峰值小于持续电流")
    if (loads.get("control_5v_a") or 0) > 1:
        raise ValueError("控制负载超过 TSR 1-4850WI 候选额定 1 A")
    if (loads.get("control_5v_a") or 0) > .6:
        raise ValueError("Rev D 的 5 V 输出按 0.60 A 筛查，启动峰值及锁断裕量待核实")
    budget = pack_review(data,loads)
    n, vin = data["branches"], data["voltage"]
    for value in (dc,peak):
        if value is not None and value*n > MOTOR_SCREEN_A:
            raise ValueError(f"Rev D 同时工作电机合计 {value*n:g} A 超过 {MOTOR_SCREEN_A:g} A 评审线，"
                             "8 A 为电池侧分配上限，保护器件可能提前断开")
    voltage, current = thresholds(), trips()
    start = startup(loads.get("external_cap_uf"))
    drop = loads.get("motor_path_drop_v")
    headroom = voltage["uv_off_v"]["low"] - MOTOR_MIN
    if vin < voltage["uv_off_v"]["low"]:
        state = "below_uv"
    elif vin < voltage["uv_recover_v"]["high"]:
        state = "hysteresis_or_tolerance"
    else:
        state = "within_start_window_at_input"
    if drop is not None and vin-drop < MOTOR_MIN:
        state = "motor_terminal_below_24v"
    reasons = [f"{k} 未提供" for k in sorted(fields) if loads.get(k) is None]
    if state != "within_start_window_at_input":
        reasons.append("电机端输入不足，或在欠压与恢复的容差区间内。禁止假定可启动")
    if drop is not None and drop >= headroom:
        reasons.append("压降吃掉欠压余量，需提高门限或降低线路压降")
    if (start["capacitive_current_a"]["high"] + (peak or 0)*n >= current["forward_a"]["low"]):
        reasons.append("电容充电与电机峰值叠加可能触发断路。须确认驱动器上电静态电流及分时启动")
    reasons.extend([
        "首次接入前确认 XT60 极性、串数、BMS 持续及峰值、充电许可。电池近端另需线束保护",
        "F0、F1/F2、F7 均为外接直流保险位，分断能力、故障电流和选择性未核实",
        "J10 使能默认下拉。正向过流锁存，但欠压、过压和反向故障可自动恢复，外部须锁存停机",
        "D1 不能保证负向瞬变低于 U2 的极限。禁止热插拔和带电反插",
        "J9 必接经验证的外部制动吸收装置。反向关断会使电机母线升压，不能依靠 TVS 或电池吸收",
        "5 V 支路独立取电，电机关闭后仍可带电。U1 短路恢复、U3 锁断与启动、线束压降未测",
        "ADC 输入范围、钳位与掉电反灌、J10 逻辑电平和外部上拉待核对",
        "分流取样误差、MOS 安全工作区、铜厚温升、端子与真实线束、CAN 终端和带载波形未验证",
        "尚无独立急停、硬件防重启或外骨骼整机安全验证。禁止直接下单、接电池带载或安装到外骨骼上"])
    if n == 4:
        reasons.append("四路仅支持原理图与接线表，F3/F4 同样外接，长星形 CAN 拓扑未经验证")
    motor_dc = None if dc is None else dc*n
    motor_peak = None if peak is None else peak*n
    return dict(revision="D", released=False, current_budget=budget, input_v=vin, pack_series=7,
                assumed_max_cell_v=MAX_CELL, motor_screen_a=MOTOR_SCREEN_A, branch_screen_a=MOTOR_SCREEN_A/n,
                routing_target=dict(motor_total_a=MOTOR_ROUTE_TARGET_A,
                                    motor_branch_a=MOTOR_ROUTE_TARGET_A/n,
                                    auxiliary_input_a=AUX_ROUTE_TARGET_A,
                                    copper_weight_oz=2,
                                    status="布线与连接器试算目标，保护阈值和实物温升仍未放行"),
                motor_dc_sum_a=motor_dc, motor_peak_sum_a=motor_peak, motor_state=state,
                motor_enable_default=False, motor_operation_verified=False, voltage_thresholds=voltage,
                current_thresholds=current, uv_drop_headroom_v=round(headroom,6),
                adc_if_vbus_equals_input_v=adc_window(vin), adc_at_53v3=adc_window(53.3),
                motor_startup=start, regen=energy_screen(loads.get("external_cap_uf"),loads.get("regen_j")),
                auxiliary=dict(output_nominal_v=5, output_rated_a=1, after_diode_at_20v=20-AUX_VF_SCREEN,
                               typical_24v_full_load_input_a=round(5/(24*.87),4),
                               load_screen_a=.6, switch_limit_a=auxiliary_limits(), switch_fault_verified=False,
                               motor_switch_independent=True),
        open_items=reasons + [
            f"板内铜箔与连接器按 {MOTOR_ROUTE_TARGET_A:g} A 总电机路径做加强试算，不能替代保护器件和实物温升验证",
            "2 oz 叠层规则已作为设计目标，制造下单前仍需确认工厂叠层、铜厚公差、过孔和端子降额",
        ])
