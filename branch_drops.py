"""在原版 D3K 副本的直角支路补原生泪滴，不移动已有 LINE、铺铜、器件或过孔。"""
from pathlib import Path
from itertools import combinations
from collections import defaultdict
from io import BytesIO
from base64 import b64decode
import json
import math
import zipfile

from shapely import Polygon, Point, union_all
from shapely.geometry.polygon import orient
from copper_d3 import objects, Nearby, flatten, encode, fill_shapes, uid, compact
from layout_audit import review_layout
from pcb_geometry import read_board, centre
from robopower import save


def original(folder):
    src = Path(__file__).parent / "docs/validation/RoboPower_D3K_try.zip"
    with zipfile.ZipFile(src) as bundle:
        page = bundle.read("RoboPower_D3K.html")
    raw = page.split(b'<script id="payload" type="application/json">')[1].split(b"</script>")[0]
    with zipfile.ZipFile(BytesIO(b64decode(json.loads(raw)["cases"]["2000"]["download"]))) as z:
        for name in z.namelist():
            if name.startswith("project/") or name in ("design.json", "positions.json"):
                file = folder / name
                if not file.resolve().is_relative_to(folder.resolve()):
                    raise ValueError(name)
                file.parent.mkdir(exist_ok=True, parents=True)
                file.write_bytes(z.read(name))


def additions(board):
    items = objects(board)
    stops = {centre(board, t.name) if t.kind == "pad" else t.a
             for t, _ in items.values() if t.kind != "track"}
    groups = defaultdict(list)
    tracks = [t for t, _ in items.values() if t.kind == "track"]
    for t in tracks:
        groups[t.layer, t.net].append(t)
    planes = {side: union_all(list(fill_shapes(board, side))).buffer(.125) for side in (1, 2)}
    result = {}
    for (side, net), lines in groups.items():
        if net in {"SENSE_P", "CAN_H", "CAN_L"}:
            continue
        existing = union_all([g for p, g in items.values() if p.net == net and p.layer in (12, side)] +
                             [Polygon(flatten(r["path"])) for r in board.teardrops.values()
                              if r["netName"] == net and r["layerId"] == side])
        for a, b in combinations(lines, 2):
            if not (a.a[1] == a.b[1] and b.a[0] == b.b[0] or b.a[1] == b.b[1] and a.a[0] == a.b[0]):
                continue
            h, v = (a, b) if a.a[1] == a.b[1] else (b, a)
            x, y = v.a[0], h.a[1]
            if (x, y) in stops or (x, y) not in (h.a, h.b, v.a, v.b):
                continue
            if (h.a[0]-x)*(h.b[0]-x)>0 or (v.a[1]-y)*(v.b[1]-y)>0:
                continue
            # 每个象限独立计算内切曲线。铜面边界与其他网络保留至少 0.25 mm。
            for dx in (h.a[0]-x, h.b[0]-x):
                for dy in (v.a[1]-y, v.b[1]-y):
                    r = min(abs(dx)-v.radius-.08, abs(dy)-h.radius-.08, .85, min(v.radius,h.radius)*2.2)
                    if r < .19:
                        continue
                    def xy(u, w):
                        return x+math.copysign(v.radius+u, dx), y+math.copysign(h.radius+w, dy)
                    border = [xy(-.09,-.09), xy(-.09,r)]
                    border.extend(xy(r*(1-math.cos(k*math.pi/32)),r*(1-math.sin(k*math.pi/32))) for k in range(17))
                    poly = Polygon(border+[xy(r,-.09)])
                    if not poly.is_valid or poly.difference(existing).area < .006:
                        continue
                    if net != "GND" and planes[side].distance(poly) < .25:
                        continue
                    guard = Nearby(items, [*board.teardrops.values(), *result.values()])
                    if guard.distance(net, side, poly, .3) < .25:
                        continue
                    refs = [h.native_id, v.native_id]
                    key = uid("T/"+str((refs, dx, dy)))
                    result[key] = dict(partitionId="", netName=net, layerId=side, groupId=0,
                                       path=encode(orient(poly,-1).exterior.coords), refs=refs, locked=False)
    return result


def create(folder):
    folder.mkdir(parents=True, exist_ok=False)
    original(folder)
    f, = folder.rglob("*.epcb2")
    before = read_board(folder)
    extra = additions(before)
    if not extra or len(before.teardrops) != 88:
        raise ValueError("原板或新增泪滴不符合预期")
    src = f.read_bytes()
    ticket = max(json.loads(line.split(b"||",1)[0]).get("ticket",0) for line in src.splitlines())
    data = "".join(compact(dict(type="TEARDROP", id=k, ticket=ticket+i))+"||"+compact(v)+"|\n"
                   for i,(k,v) in enumerate(extra.items(),1))
    f.write_bytes(src.rstrip(b"\r\n")+b"\n"+data.encode())
    after = read_board(folder)
    if (after.pieces != before.pieces or after.fills != before.fills or after.components != before.components
            or len(after.teardrops) != 88+len(extra) or not review_layout(after)["passed"]):
        raise ValueError("复核失败")
    report = dict(original=88, added=len(extra), total=len(after.teardrops),
                  tracks=sum(p.kind=="track" for p in after.pieces), original_geometry_unchanged=True,
                  added_nets=sorted(set(t["netName"] for t in extra.values())), hardware_released=False)
    save(folder/"teardrops.json",report)
    print(report)


if __name__ == "__main__":
    import sys
    create(Path(sys.argv[1]))
