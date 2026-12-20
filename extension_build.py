"""基于已回读的 16 套工程构建嘉立创专业版扩展。只打包面板、共用规则和原生模板。"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from trial_package import CASES, PAGE, check_page, verify

ROOT = Path(__file__).resolve().parent
EXT = ROOT / "extension"
WEB = ROOT / "studio"
TRIAL = ROOT / "docs" / "validation" / "RoboPower_D3K2_try.zip"


def footprint_ids(project, roles):
    # 从已核对的 PCB 模板读出三个板座各自的封装 ID，供当前板识别使用。
    files = json.loads(gzip.decompress(project))
    source, = [v for k, v in files.items() if k.endswith(".epcb2")]
    attrs = {}
    for line in source.splitlines():
        if not line.startswith('{"type":"ATTR"'):
            continue
        row = json.loads(line.split("||", 1)[1][:-1])
        if row.get("key") in {"Designator", "Footprint"}:
            attrs.setdefault(row["parentId"], {})[row["key"]] = row["value"]
    return {a["Designator"]: a["Footprint"] for a in attrs.values() if a.get("Designator") in roles}


def payload(page):
    check_page(page)
    marker = b'<script id="payload" type="application/json">'
    data = json.loads(page.split(marker, 1)[1].split(b"</script>", 1)[0])
    small = {k: data[k] for k in ("base", "roles", "titles", "motors", "can", "presets", "compact_codes",
                                   "limits", "tht", "plan", "signal_hints")}
    small["cases"] = {}
    files = {}
    for key in sorted(CASES):
        case = data["cases"][key]
        current = {k: case[k] for k in ("pins", "rows", "compact")}
        raw = base64.b64decode(case["project"], validate=True)
        if key.startswith("2"):
            current["footprints"] = footprint_ids(raw, data["roles"])
            if set(current["footprints"]) != set(data["roles"]):
                raise ValueError(f"{key} 插座封装不完整")
        small["cases"][key] = current
        files["templates/" + key + ".gz"] = raw
    ids = {tuple(c["footprints"][ref] for ref in small["roles"])
           for c in small["cases"].values() if "footprints" in c}
    if len(ids) != 8:
        raise ValueError("双路模板插座无法区分")
    return small, files


def make_files(page):
    small, files = payload(page)
    html = (EXT / "index.html").read_text(encoding="utf-8")
    style = [EXT / "panel.css"]
    scripts = [WEB / "design.js", WEB / "sockets.js", WEB / "review_core.js",
               EXT / "board.js", EXT / "assist.js", EXT / "icons.js", EXT / "panel.js", EXT / "wire.js", EXT / "events.js"]
    value = json.dumps(small, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    html = html.replace("/* STYLE */", "\n".join(f.read_text(encoding="utf-8") for f in style))
    html = html.replace("/* SCRIPT */", "\n".join(f.read_text(encoding="utf-8") for f in scripts))
    html = html.replace("/* DATA */", value.replace("<", r"\u003c").replace("&", r"\u0026"))
    files["iframe/index.html"] = html.encode("utf-8")
    for path, source in [("extension.json", "extension.json"), ("dist/index.js", "entry.js")]:
        files[path] = (EXT / source).read_text(encoding="utf-8").encode("utf-8")
    files["images/logo.png"] = (EXT / "logo.png").read_bytes()
    return files


def read_page(path):
    if path.suffix == ".html":
        return path.read_bytes()
    verify(path)
    with ZipFile(path) as z:
        return z.read(PAGE)


def check_extension(path, page):
    expected = make_files(page)
    with ZipFile(path) as z:
        if sorted(z.namelist()) != sorted(expected) or z.testzip():
            raise ValueError("扩展文件列表或校验错误")
        for key, raw in expected.items():
            if raw != z.read(key):
                raise ValueError(f"扩展中的 {key} 与当前代码或模板不符")
    return sha256(path.read_bytes()).hexdigest()


def build(path, page):
    if path.suffix != ".eext":
        raise ValueError("输出须为 .eext 扩展包")
    path.parent.mkdir(parents=True, exist_ok=True)
    files = make_files(page)
    with ZipFile(path, "x") as z:
        for name, value in sorted(files.items()):
            # 固定文件顺序与时间，同一源码和模板可重复生成相同的包。
            z.writestr(ZipInfo(name), value, compress_type=ZIP_DEFLATED, compresslevel=9)
    return check_extension(path, page)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--source", type=Path, default=TRIAL)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    digest = (check_extension if args.check else build)(args.output, read_page(args.source))
    print("已回读扩展与 16 套内置工程", args.output.name, digest)
