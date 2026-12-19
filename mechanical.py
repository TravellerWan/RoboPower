"""装配投影、丝印与焊盘的粗筛。字宽按近似等宽字符计算，仍需核对实际制版字库。"""
from itertools import combinations
from board_view import body_box
from pcb_geometry import Copper, gap, box_gap

def screens(board):
    boxes = {ref: body_box(board,ref) for ref in board.components}
    bodies = {ref:b for ref,b in boxes.items() if b[0]!=b[2]}
    errors, warnings = [], []
    margins = []
    for name,box in bodies.items():
        rim = min(box[0],box[1],board.width-box[2],board.height-box[3])
        if rim < 0:
            errors.append(f"{name} 超出板框")
        for x,y in board.holes:
            space = box_gap(box,(x,y,x,y))
            margins.append(space)
            if space < 4:
                errors.append(f"{name} 到孔中心 {space:.2f} mm")
        body = Copper(name, "", 1, box[:2], box[2:], 0, True)
        for piece in board.pieces:
            if piece.kind == "pad" and not piece.name.startswith(name+"-") and gap(body,piece) < .15:
                errors.append(f"{name} 包络覆盖 {piece.name} 或相距不足 0.15 mm")
    for a,b in combinations(bodies,2):
        sep = box_gap(bodies[a], bodies[b])
        if sep < .2:
            errors.append(f"{a} 与 {b} 外形间隙 {sep:.2f} mm")
    ink = []
    for x,y,text,size in board.text:
        rx = .33*len(text)*size
        ry = .56*size
        p=Copper(text,"",3,(x-rx,y-ry),(x+rx,y+ry),0,True)
        for name,box in bodies.items():
            if box_gap(p.box,box) < .1:
                warnings.append(f"{text} 靠近 {name} 外壳")
        for via in board.pieces:
            if via.kind == "via" and gap(via,p) < .04:
                warnings.append(f"{text} 遮住过孔 {via.name}")
        ink.append(p)
    for a,b,width in board.silk:
        ink.append(Copper("线"+str(a),"",3,a,b,width/2))
    for a,b in combinations(ink,2):
        if (a.rect or b.rect) and gap(a,b)<.08:
            warnings.append(f"丝印相交 {a.name} / {b.name}")
    for mark in ink:
        x,y,u,v = mark.box
        if min(x,y,board.width-u,board.height-v)<.25:
            errors.append(f"{mark.name} 近板边")
        for pad in board.pieces:
            if pad.kind == "pad" and gap(mark,pad) < .18:
                errors.append(f"丝印 {mark.name} 与 {pad.name} 过近")
    return dict(errors=errors, warnings=warnings, min_mount_to_body_mm=round(min(margins),3),
                scope="元件外形包络估算，未含插头、螺丝刀与弯线空间。丝印按近似字宽筛查。")
