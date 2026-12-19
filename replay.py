"""复跑 D3K 体验包的双路、四路、异常恢复、换座和通用规划，过程无需桌面编辑器。"""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import zipfile

from draft import create_draft, check_draft, validate_custom
from pcb_geometry import read_board
from protection import screen
from robopower import load
from studio import case_spec
from trial_package import PAGE, ROOT, verify

PUBLIC = ROOT / "docs" / "validation"
TRIAL = PUBLIC / "RoboPower_D3K_try.zip"


def require(test, message):
    if not test:
        raise ValueError(message)


def canonical(name, raw):
    """仅去掉索引记录和文档头中的两项生成时间，保留版本以外的全部字段和图元。"""
    def remove_stamp(obj):
        require(str(obj["version"]) == str(obj["updateTime"]) and str(obj["version"]).isdigit(),
                name + " 的生成版本与时间无法对应")
        return {key: value for key, value in obj.items() if key not in ("version", "updateTime")}

    if name.endswith(".eprj3"):
        doc = json.loads(raw)
        for group in ("schematics", "sheets", "pcbs"):
            rows = doc["profile"].get(group, {})
            for key, row in rows.items():
                rows[key] = remove_stamp(row)
        return doc
    rows = []
    for line in raw.decode("utf-8-sig").splitlines():
        if line.startswith('{"type":"DOCHEAD"}||'):
            require(line.endswith("|"), name + " 文档头截断")
            rows.append(remove_stamp(json.loads(line[:-1].split("||", 1)[1])))
        else:
            rows.append(line)
    return rows


def check_project(folder, case):
    src = {p.relative_to(folder).as_posix(): p for p in (folder / "project").rglob("*") if p.is_file()}
    with zipfile.ZipFile(BytesIO(b64decode(case["download"], validate=True))) as archive:
        require(set(src) == {n for n in archive.namelist() if n.startswith("project/")}, "原生文件集有变化")
        for name, path in src.items():
            require(canonical(name, path.read_bytes()) == canonical(name, archive.read(name)), name + " 内容有变化")
    pins = load(folder / "design.json")["pins"]
    require(pins == case["pins"], "针脚与预览不一致")
    return pins


def run(work):
    print("体验包校验通过", verify(TRIAL))
    with zipfile.ZipFile(TRIAL) as z:
        raw = z.read(PAGE)
    cases = json.loads(raw.split(b'<script id="payload" type="application/json">', 1)[1]
                       .split(b"</script>", 1)[0])["cases"]
    del raw

    def generate(key, spec):
        folder = work / key
        create_draft(folder, spec)
        check_draft(folder)
        return check_project(folder, cases[key])

    base = generate("2000", load(ROOT / "examples" / "rev_d.json"))
    require(len(base) == 47 and sum(map(len, base.values())) == 118, "双路数量有变化")
    require(base["J3"] == ["PWR_1", "GND", "CAN_L", "CAN_H"], "J3 脚序有变化")
    a = work / "2000"
    before = sha256((a / "draft_manifest.json").read_bytes()).digest()
    geometry = load(a / "geometry.json")
    layout = load(a / "layout_check.json")
    require(geometry["connected_networks"] == 26 and not geometry["corners"]["right_or_acute"], "网络或转角异常")
    require(layout["kelvin"]["independent"] and layout["kelvin"]["area_mm2"] == 16.69375, "取样线有变化")
    print("A  双路 47 位号，118 脚，26 网，R8 取样回路 16.69375 mm²")

    quad = generate("4000", load(ROOT / "examples" / "quad_d3.json"))
    require(set(quad) - set(base) == {"D7", "D8", "J5", "J6", "F3", "F4"}
            and sum(map(len, quad.values())) == 136 and all(quad.get(k) == v for k, v in base.items()),
            "四路没有完整保留原双路网络")
    print("B  四路原理图新增 6 个位号和 18 脚，原 118 脚的网络保留")

    spec = case_spec("2", "000")
    spec["loads"] = {"branch_dc_a": 2.8, "control_5v_a": .45}
    try:
        screen(spec)
    except ValueError as exc:
        require("5.6 A" in str(exc) and "4.5 A" in str(exc), "异常原因有变化")
    else:
        raise ValueError("未拦截过流输入")
    spec["loads"]["branch_dc_a"] = 1.5
    require(screen(spec)["motor_dc_sum_a"] == 3, "恢复后电流不符")
    create_draft(work / "recovered", spec)
    check_draft(work / "recovered")
    require(screen(dict(spec, voltage=20))["motor_state"] == "below_uv", "20 V 电机欠压未识别")
    print("C  拦截 5.6 A，恢复至 3 A 后生成成功。20 V 另测电机欠压")

    compact = generate("2100", case_spec("2", "100"))
    require(compact == base, "换座发生改网")

    def pitch(folder):
        board = read_board(folder)
        return round(abs(board.pads["J8-2"][0] - board.pads["J8-1"][0]), 3)

    require((pitch(a), pitch(work / "2100")) == (5.08, 2.5), "J8 孔距有误")
    print("D  J8 孔距从 5.08 改为 2.50 mm，换座前后保留同一组网络")

    plan = load(ROOT / "examples" / "mixed_robot.json")
    create_draft(work / "planning", plan)
    check_draft(work / "planning")
    result = validate_custom(plan)
    require((result["requested_a"], result["available_a"]) == (5, 6.5), "通用规划结果有变化")
    plan["channels"][1]["current_a"] = 5
    require(abs(validate_custom(plan)["excess_a"] - 1.3) < 1e-6, "通用规划未识别超额")
    check_draft(a)
    require(sha256((a / "draft_manifest.json").read_bytes()).digest() == before, "双路原件发生变化")
    print("E  通用规划需求 5 A，可用 6.5 A，第二路改为 5 A 后超额 1.3 A")
    print("通过。原始双路未改变。本次为离线复跑，未执行原生 DRC 或硬件测试。")


if __name__ == "__main__":
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        run(Path(folder))
