"""对实际导出的顶层铜图做虚拟去焊盘试验。仅操作内存掩模，原始文件保持不变。"""
import argparse
from pathlib import Path
import math

import cv2
from fabrication_audit import CopperMap, require
from layout_audit import SENSE
from pcb_geometry import read_board
from robopower import save


def cut_test(mask, centre, size, ppm, sense, force):
    # 顶面通孔中心是空的，使用孔壁外 0.12 mm 采样，避开孔内空白。
    def point(pin):
        _, x, y, drill = pin
        return int((x + (drill/2 + .12 if drill else 0))*ppm), int(y*ppm)

    def connected(plane):
        _, labels = cv2.connectedComponents(plane, connectivity=8)
        x, y = point(sense)
        u, v = point(force)
        require(labels[y, x] and labels[v, u], "取样与主电流焊盘必须都有实铜")
        return bool(labels[y, x] == labels[v, u])

    work = mask.astype("uint8", copy=True)
    require(connected(work), "切除前取样线与主线路应相连")
    (x, y), (w, h) = centre, size
    x1, x2 = math.floor((x-w/2)*ppm), math.ceil((x+w/2)*ppm)
    y1, y2 = math.floor((y-h/2)*ppm), math.ceil((y+h/2)*ppm)
    # 多去一圈边界像素，避免焊盘边缘离散化后出现铜屑。
    require(x1 > 1 and y1 > 1 and x2+1 < work.shape[1] and y2+1 < work.shape[0], "焊盘越界")
    work[y1-1:y2+1, x1-1:x2+1] = 0
    return dict(before_connected=True, after_connected=connected(work), edge_margin_pixels=1)


def inspect_pickups(copper, board):
    findings = []
    for (pad, sense, net), force in zip(SENSE, ("Q2-2", "F1-1"), strict=True):
        x, y, w, h, name, rectangular, drill = board.pads[pad]
        require(rectangular and not drill and name == net, "只支持本模板的矩形贴片分流器")
        for ref in (sense, force, pad):
            reported = copper.pins[ref]
            require(reported[0] == net and math.dist(reported[1:3], board.pads[ref][:2]) < .005,
                    "IPC 与源 PCB 位号不符 "+ref)
        case = cut_test(copper.mask(0, net), (x, y), (w, h), copper.ppm, copper.pins[sense], copper.pins[force])
        findings.append(dict(case, pad=pad, sense=sense, force=force, net=net))
    return dict(ppm=copper.ppm, paths=findings, passed=all(not r["after_connected"] for r in findings),
                hardware_verified=False, scope="顶层离散铜形。虚拟删除 R8 单个焊盘并外扩一个像素，检查指定焊点之间是否仍有旁路。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports_parent", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    results = []
    for resolution in (24, 32):
        copper = CopperMap(args.exports_parent, resolution)
        copper.connected()
        results.append(inspect_pickups(copper, read_board(args.source)))
        del copper
    print(results)
    if args.output:
        require(not args.output.exists(), "报告文件已存在")
        save(args.output, results)
    raise SystemExit(0 if all(x["passed"] for x in results) else 1)
