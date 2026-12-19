"""按实际顶层 Gerber 重建 R8 局部铜形。颜色区分虚拟切除后两侧连通域，不更改几何。"""
import argparse
from pathlib import Path
import math

import cv2
import numpy as np

from fabrication_audit import CopperMap, require
from kelvin_gerber import inspect_pickups
from layout_audit import SENSE
from pcb_geometry import read_board


def rgb(value):
    return bytes.fromhex(value)[::-1]


def crop_images(folder, source, target, tag):
    ppm = 32
    data = CopperMap(folder, ppm)
    data.connected()
    board = read_board(source)
    report = inspect_pickups(data, board)
    require(report["passed"], "存在旁路或文件不匹配，拒绝标示取样支线")
    # 两版使用同一坐标系，工作台在图外列出长度和误差边界。
    x0, y0, x1, y1 = 36, 40, 62, 61
    section = (slice(y0*ppm, y1*ppm), slice(x0*ppm, x1*ppm))
    copper = data.labels[0][section]
    pixels = np.empty((*copper.shape, 3), dtype=np.uint8)
    pixels[:] = tuple(rgb("0c2330"))
    pixels[copper != 0] = tuple(rgb("2d585b"))
    pixels[data.mask(0, "GND")[section]] = tuple(rgb("183d41"))
    highlight = ("65edcf", "ffb56b")
    power = ("297d70", "a35d32")
    holes = []
    for i, (pad, sense, net) in enumerate(SENSE):
        x, y, w, h = board.pads[pad][:4]
        x, y = x-x0, y-y0
        border = (slice(math.floor((y-h/2)*ppm)-1, math.ceil((y+h/2)*ppm)+1),
                  slice(math.floor((x-w/2)*ppm)-1, math.ceil((x+w/2)*ppm)+1))
        holes.append(border)
        mask = data.mask(0, net)[section].astype("uint8", copy=True)
        pixels[mask > 0] = tuple(rgb(power[i]))
        pixels[border][mask[border] > 0] = tuple(rgb(highlight[i]))
        mask[border] = 0
        _, cc = cv2.connectedComponents(mask, connectivity=8)
        sx, sy = board.pads[sense][:2]
        label = cc[int((sy-y0)*ppm), int((sx-x0)*ppm)]
        require(label > 0, "取样点缺失")
        pixels[cc == label] = tuple(rgb(highlight[i]))
    target.mkdir(exist_ok=True, parents=True)
    for code in (0, 1, 2):
        image = pixels.copy()
        if code:
            image[holes[code-1]] = tuple(rgb("0c2330"))
        ok, buf = cv2.imencode(".png", np.flipud(image), [cv2.IMWRITE_PNG_COMPRESSION, 8])
        require(ok, "局部铜图编码失败")
        name = target / f"{tag}_tap_{code}.png"
        with name.open("xb") as stream:
            stream.write(buf.tobytes())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("exports_parent", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--tag", choices=("d3", "d3k", "d3k2"), default="d3k2")
    args = cli.parse_args()
    cv2.setNumThreads(1)
    crop_images(args.exports_parent, args.source, args.output, args.tag)
