"""打包及回读单页工作台。--check 只需 Python 标准库，不执行 HTML，也不解压到磁盘。"""
from __future__ import annotations

import argparse
from base64 import b64decode
import csv
from hashlib import sha256
import gzip
from io import BytesIO, StringIO
from itertools import product
import json
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parent
PAGE = "RoboPower_D3K2.html"
CASES = {m + "".join(bits) for m in "24" for bits in product("01", repeat=3)}
EXAMPLES = ("can_flipped.csv", "bom_conflict.csv", "harness.json", "mixed_robot.json")
COMPARE = {"2000": "compare/A_default.epcb2", "2100": "compare/B_J8_XH.epcb2"}
SOCKETS = (
    ("J8", "control_5v", "KF128_2P_5.08_BOARD", "XH_CONTROL_5V_BOARD"),
    ("J10", "motor_io", "TH_508_3P", "XH_MOTOR_IO_BOARD"),
    ("J7", "adc", "KF128_2P_ADC_5.08_BOARD", "XH_ADC_BOARD"),
)
TABLES = ("smt_bom.csv", "hand_assembly.csv", "external_harness.csv")


def check_names(names):
    if len(names) != len(set(n.casefold() for n in names)):
        raise ValueError("压缩文件内有重名路径")
    for name in names:
        if (not name or name.startswith("/") or ".." in PurePosixPath(name).parts
                or "\\" in name or ":" in name or name != str(PurePosixPath(name))):
            raise ValueError("工程只接受规范相对路径")
    return set(names)


def check_paths(archive):
    # Windows 上 zipfile 会将反斜杠规范成斜杠。先核对原始条目，再按规范路径读取。
    names = check_names([info.orig_filename for info in archive.infolist()])
    if names != set(archive.namelist()):
        raise ValueError("文件名在读取时发生变化")
    if sum(info.file_size for info in archive.infolist()) > 48 * 1024**2:
        raise ValueError("超出体验包大小范围")
    if archive.testzip():
        raise ValueError("压缩文件损坏")
    return names


def check_mapping(key, case, spec):
    expected = {row[0] for row, bit in zip(SOCKETS, key[1:], strict=True) if bit == "1"}
    if sorted(expected) != sorted(case["compact"]) or int(key[0]) != spec["branches"]:
        raise ValueError(key + " 预置板座或支路映射不符")
    for (_, role, normal, compact), bit in zip(SOCKETS, key[1:], strict=True):
        if spec["connector_plan"][role]["board_family"] != (compact if bit == "1" else normal):
            raise ValueError(key + " 板座定义错误 " + role)


def check_case(key, case):
    dual = key.startswith("2")
    if case["kind"] != ("pcb" if dual else "schematic"):
        raise ValueError(key + " 模板类型不符")
    refs = [row["ref"] for row in case["rows"]]
    if len(set(refs)) != (47 if dual else 53) or sorted(case["pins"]) != sorted(refs):
        raise ValueError(key + " 位号重复、遗漏或与针脚不一致")
    with gzip.GzipFile(fileobj=BytesIO(b64decode(case["project"], validate=True))) as src:
        native = src.read(8 * 1024**2 + 1)
    if len(native) > 8 * 1024**2:
        raise ValueError("内嵌工程超出大小范围")
    files = json.loads(native)
    with zipfile.ZipFile(BytesIO(b64decode(case["download"], validate=True))) as z:
        names = check_paths(z)
        if set(files) != {n for n in names if n.startswith("project/")}:
            raise ValueError(key + " 两种导出方式的原生文件集不一致")
        if any(z.read(n) != content.encode("utf8") for n, content in files.items()):
            raise ValueError(key + " 定制导出的原生文件与模板不一致")
        check_mapping(key, case, json.loads(z.read("design_spec.json")))
        record = json.loads(z.read("draft_manifest.json"))
        digests = {n: sha256(z.read(n)).hexdigest() for n in names if n != "draft_manifest.json"}
        if record["files"] != digests or record["hardware_released"] is not False or record["native_drc"] is not False:
            raise ValueError(key + " 工程摘要不符或误用放行状态")
        extensions = sorted(PurePosixPath(p).suffix for p in files)
        required = [".ecfg", ".esch2", ".eprj3"] + ([".epcb2"] if dual else [])
        if extensions != sorted(required):
            raise ValueError(key + " 原生文件数量或类型不符")
        if dual and (json.loads(z.read("geometry.json"))["corners"]["violations"] or
                     case["facts"]["corners"]["violations"] != 0 or
                     case["layout_check"]["passed"] is not True or
                     json.loads(z.read("layout_check.json")) != case["layout_check"]):
            raise ValueError(key + " 布线报告不匹配")
        assembled = []
        for name in TABLES:
            reader = csv.reader(StringIO(z.read(name).decode("utf-8-sig")))
            next(reader)
            assembled.extend(row[0] for row in reader)
        if sorted(assembled) != sorted(refs):
            raise ValueError(key + " 三份装配清单未完整且唯一地覆盖位号")
        wires = list(csv.DictReader(StringIO(z.read("wiring.csv").decode("utf-8-sig"))))
        actual = sorted((r["位号"], r["脚号"], r["网络"]) for r in wires)
        target = sorted((ref, str(n), net) for ref, nets in case["pins"].items()
                        if ref.startswith(("J", "F")) for n, net in enumerate(nets, 1))
        if actual != target:
            raise ValueError(key + " 接线表需要完整覆盖所有接口的脚号和网络")
        if key in COMPARE:
            return z.read(next(n for n in files if n.endswith(".epcb2")))


def check_page(page):
    marker = b'<script id="payload" type="application/json">'
    _, start, tail = page.partition(marker)
    raw, end, _ = tail.partition(b"</script>")
    if not start or not end or marker in tail:
        raise ValueError("单页模板数据缺失或重复")
    data = json.loads(raw)
    if data["offline"] is not True or data["nonce"] or set(data["cases"]) != CASES:
        raise ValueError("单页模板不完整或不是离线版")
    boards = {}
    for key, case in data["cases"].items():
        board = check_case(key, case)
        if board is not None:
            boards[COMPARE[key]] = board
    return boards


def sums(files):
    return "".join(f"{sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files)).encode("ascii")


def verify(path):
    """只接受本工具的体验包目录结构。摘要用于检查文件一致性。"""
    with zipfile.ZipFile(path) as z:
        expected = {PAGE, "START.txt", "SHA256SUMS.txt", *COMPARE.values(), *("examples/" + k for k in EXAMPLES)}
        if check_paths(z) != expected:
            raise ValueError("体验包有缺失或额外文件")
        contents = {k: z.read(k) for k in expected if k != "SHA256SUMS.txt"}
        if z.read("SHA256SUMS.txt") != sums(contents):
            raise ValueError("体验包摘要不匹配")
        for name, raw in check_page(contents[PAGE]).items():
            if contents[name] != raw:
                raise ValueError("对照板与内嵌工程不一致")
    return sha256(path.read_bytes()).hexdigest()


def build(destination, page=None):
    if destination.exists():
        raise FileExistsError(destination)
    if page is None:
        from studio import render_page
        page = render_page(True)
    files = {PAGE: page, "START.txt": (ROOT / "docs" / "trial_start.txt").read_bytes()}
    for name in EXAMPLES:
        files["examples/" + name] = (ROOT / "examples" / name).read_bytes()
    files.update(check_page(page))
    files["SHA256SUMS.txt"] = sums(files)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as z:
        for name, raw in files.items():
            z.writestr(name, raw)
    return verify(destination)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--check", action="store_true", help="只读检查已下载的体验包")
    args = cli.parse_args()
    digest = verify(args.output) if args.check else build(args.output)
    print("已核对 16 份预置工程、A/B 对照板和体验包", args.output.name, digest)
