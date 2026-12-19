"""在默认双路的顶层铜形副本上构造同网并线反例，不生成错误 PCB 或制造文件。"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

from fabrication_audit import CopperMap, require
from kelvin_gerber import cut_test, inspect_pickups
from pcb_geometry import read_board
from robopower import save


# 板坐标，单位 mm。主铜旁边起笔，在 R8.1 左侧绕过它并搭到通往 U2.9 的细线上。
LINE_MM = ((45.75, 56.5), (45.75, 52.0), (47.0, 50.75), (47.75, 50.75))
WIDTH_MM = .23


def bridge_mask(shape, ppm):
    line = np.zeros(shape, dtype=np.uint8)
    points = np.rint(np.asarray(LINE_MM) * ppm).astype(np.int32)
    cv2.polylines(line, [points], False, 1, max(1, round(WIDTH_MM * ppm)), cv2.LINE_8)
    return line.astype(bool)


def try_fault(copper, board):
    reference = inspect_pickups(copper, board)
    require(reference["passed"], "基准板本身存在旁路，不能进行此演示")
    before = copper.mask(0, "SENSE_P")
    bridge = bridge_mask(before.shape, copper.ppm)
    require(not np.any(bridge & (copper.labels[0] != 0) & ~before), "演示搭到了异网铜")
    for x, y in (LINE_MM[0], LINE_MM[-1]):
        require(before[round(y * copper.ppm), round(x * copper.ppm)], "演示没有接到原有铜线")
    pad = board.pads["R8-1"]
    sense, force = copper.pins["U2-9"], copper.pins["Q2-2"]
    def inspect(plane):
        return cut_test(plane, pad[:2], pad[2:4], copper.ppm, sense, force)

    # 复测原铜层确认示例与真正的工程数据相互独立。
    simulated = inspect(before | bridge)
    normal = reference["paths"][0]
    restored = inspect(copper.mask(0, "SENSE_P"))
    require(simulated["after_connected"] and not restored["after_connected"], "盘外旁路演示没有区分正常与错误接法")
    require(all(normal[k] == v for k, v in restored.items()), "基准铜形发生变化")
    return dict(ppm=copper.ppm, normal={k: normal[k] for k in restored}, simulated=simulated, restored=restored)


def report(folder, source):
    board = read_board(source)
    runs = []
    for ppm in (24, 32):
        copper = CopperMap(folder, ppm)
        copper.connected()
        runs.append(try_fault(copper, board))
        del copper
    return dict(board="D3K2", pad="R8-1", net="SENSE_P", sense="U2-9", force="Q2-2",
                line_mm=LINE_MM, width_mm=WIDTH_MM, runs=runs, synthetic=True, hardware_verified=False,
                scope="默认双路 Gerber 顶层副本增加同网旁路，按像素取整。仅演示连通关系，不写入工程。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports_parent", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    require(not args.output.exists(), "报告文件已存在")
    result = report(args.exports_parent, args.source)
    save(args.output, result)
    print(result["runs"])
