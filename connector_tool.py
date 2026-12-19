"""连接器快速替换命令行工具。

示例
    python connector_tool.py examples/rev_d.json out/connector_swap \
        --role motor --field-family KF128_4P_5.08_BOARD

它只生成新配置和替换报告，不改原工程、不替换嘉立创库模型，也不提交作品。
"""
import argparse
from pathlib import Path

from connectors import connector_change_report, connector_plan, write_connector_files
from robopower import load, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--role", required=True)
    parser.add_argument("--board-family")
    parser.add_argument("--field-family")
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    if not args.board_family and not args.field_family:
        parser.error("至少指定 --board-family 或 --field-family")
    if args.output.exists():
        parser.error("输出目录必须不存在")
    spec = load(args.spec)
    before = connector_plan(spec)
    # 合并目标角色的一侧，不回退其他接口或同一接口的另一侧。
    from copy import deepcopy
    edited = deepcopy(spec)
    selected = edited.setdefault("connector_plan", {}).setdefault(args.role, {})
    for key, value in (("board_family", args.board_family), ("field_family", args.field_family)):
        if value:
            selected[key] = value
    after = connector_plan(edited)
    previous = connector_plan(load(args.previous)) if args.previous else before
    args.output.mkdir(parents=True)
    write_connector_files(args.output, after, connector_change_report(previous, after))
    save(args.output / "design_spec.json", edited)
    print(args.output)
    print("changed", connector_change_report(previous, after)["changed"])


if __name__ == "__main__":
    main()
