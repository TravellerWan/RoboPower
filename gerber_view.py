"""用嘉立创导出的 Gerber 和 IPC 独立生成顶视方向铜层实图。无浏览器依赖。"""
from __future__ import annotations

import argparse
from pathlib import Path
import cv2
import numpy as np

from fabrication_audit import CopperMap
from board_view import group
from robopower import save


PALETTE = {"ground":"#21836d","power":"#f6af53","aux":"#67e6bc","can":"#4ad9ff",
           "signal":"#c8b1ff","other":"#93a5b0","mask":"#102535"}


def colour(key):
    return tuple(bytes.fromhex(PALETTE[key][1:])[::-1])


def render(folder,output,ppm=24):
    cv2.setNumThreads(1)
    board=CopperMap(folder,ppm)
    check=board.connected()
    check["can_reference"]=board.reference()
    check["orientation"]="top_view"
    check["palette"]=PALETTE
    check["hardware_released"]=False
    check["layers"]={}
    output.mkdir(parents=True,exist_ok=False)
    for side,name in enumerate(("top","bottom")):
        labels=board.labels[side]
        legend=np.empty((int(labels.max())+1,3),np.uint8)
        legend[:]=colour("other")
        legend[0]=colour("mask")
        assigned=set()
        for net,ids in board.net_ids[side].items():
            if set(ids)&assigned:
                raise ValueError("一片铜对应多个网络")
            assigned.update(ids)
            legend[ids]=colour(group(net))
        pixels=legend[labels]
        count=np.count_nonzero(labels)
        gnd=int(np.count_nonzero(board.mask(side,"GND")))
        check["layers"][name]=dict(gnd_mm2=round(gnd/(ppm**2),2),
             total_copper_mm2=round(count/(ppm**2),2),ratio_pct=round(100*gnd/labels.size,2))
        # 铜形输入 y 从板底向上增大。两张图片均从顶面观察，坐标不做水平镜像。
        success,data=cv2.imencode(".png",np.flipud(pixels))
        if not success:
            raise ValueError("铜面图像写入失败")
        (output/f"{name}.png").write_bytes(data.tobytes())
    save(output/"coverage.json",check)
    return check


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--ppm",type=int,default=24)
    args=parser.parse_args()
    print(render(args.folder,args.output,args.ppm))
