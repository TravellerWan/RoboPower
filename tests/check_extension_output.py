"""只读核对实际面板导出的文件和分组。由 extension_walk.cjs 调用。"""
from __future__ import annotations

import csv
import gzip
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def table(z, name):
    return list(csv.DictReader(StringIO(z.read(name).decode("utf-8-sig"))))


def numbered_pins(case):
    return sorted((ref, str(i), net) for ref, pins in case["pins"].items()
                  if ref.startswith(("J", "F")) for i, net in enumerate(pins, 1))


def verify_board(path, case):
    with path.open(encoding="utf-8-sig", newline="") as src:
        rows = list(csv.DictReader(src))
    expected = numbered_pins(case)
    assert len(expected) == 32
    assert sorted((r["位号"], r["脚号"], r["板端网络"]) for r in rows) == expected
    # 客户端没给出料号时不能悄悄把模板候选塞进板上料号。
    if source := os.environ.get("ROBO_NATIVE_DATA"):
        parts = json.loads(Path(source).read_text(encoding="utf-8-sig"))
        actual = {p["ref"]: (p.get("mpn") or "", p.get("code") or "") for p in parts}
    else:
        actual = {r["ref"]: (r["manufacturer_part"] or "", r["supplier_part"] or "") for r in case["rows"]}
    for row in rows:
        assert (row["板上型号"], row["板上料号"]) == actual[row["位号"]]


def verify_references(files, has_pcb):
    # CLI 单文件校验看不到工程索引。再核对板、原理图、图页及 PCB 的实际归属。
    index, = [v for k, v in files.items() if k.endswith(".eprj3")]
    profile = json.loads(index)["profile"]
    board, = profile["boards"]
    sch, = profile["schematics"]
    assert profile["boards"][board]["uuid"] == board
    assert len(profile["pcbs"]) == int(has_pcb)
    entries = [(".ecfg", "SCH", "schematics"), (".esch2", "SCH_PAGE", "sheets")]
    if has_pcb:
        entries.append((".epcb2", "PCB", "pcbs"))
    for suffix, kind, section in entries:
        name, = [n for n in files if n.endswith(suffix)]
        uid, = profile[section]
        item = profile[section][uid]
        lines = files[name].splitlines()
        heads = [(i, json.loads(s.split("||", 1)[1][:-1])) for i, s in enumerate(lines)
                 if s.startswith('{"type":"DOCHEAD"')]
        (i, header), = [(i, head) for i, head in heads if head["docType"] == kind]
        assert header["uuid"] == uid == item["uuid"]
        meta_header, raw = lines[i + 1].split("||", 1)
        assert json.loads(meta_header)["type"] == "META"
        meta = json.loads(raw[:-1])
        if kind == "SCH_PAGE":
            assert meta["schematic"] == item["schematic_uuid"] == sch
        else:
            assert meta["board"] == item["board"] == board
        if os.environ.get("ROBO_CHECK_FORMAT") == "1":
            with TemporaryDirectory(dir=".cache") as work:
                path = Path(work) / Path(name).name
                path.write_bytes(files[name].encode("utf-8"))
                cmd = [os.getenv("LCEDA_EXE", "lceda-pro"), "format", "validate", "--file", str(path.resolve())]
                result = json.loads(subprocess.check_output(cmd, timeout=60))["value"]
                summary = result["summary"]
                assert result["ok"] and summary["error"] == summary["warning"] == 0, summary
                assert all(p["code"] == "REF_UNVERIFIABLE" and p["field"] in ("board", "schematic")
                           and p["value"] == meta[p["field"]] for p in result.get("problems", []))
                print("嘉立创格式检查", name, summary)


def verify_case(archive, template, key, case, groups, voltage):
    with ZipFile(archive) as project:
        assert not project.testzip()
        assert len(set(project.namelist())) == len(project.namelist())
        assert {k for k in project.namelist() if k.startswith("project/")} == set(template)
        for name, value in template.items():
            if name.endswith(".esch2"):
                value = value.replace("29.4 V   CASE", f"{voltage} V   CASE")
                assert f"{voltage} V   CASE" in value
            assert project.read(name) == value.encode("utf-8"), name
        verify_references({name: project.read(name).decode("utf-8") for name in template}, key[0] == "2")
        spec = json.loads(project.read("design_spec.json"))
        assert spec["voltage"] == voltage and spec["branches"] == int(key[0])
        assert bool([n for n in template if n.endswith(".epcb2")]) == (key[0] == "2")
        wires = table(project, "wiring.csv")
        assert [r["网络"] for r in wires if r["板端"] == "J8"] == ["CTRL5", "GND"]
        assert [r["网络"] for r in wires if r["板端"] == "J3"] == ["PWR_1", "GND", "CAN_L", "CAN_H"]
        assert len(wires) == (32 if key[0] == "2" else 44)
        assert sorted((r["板端"], r["脚号"], r["网络"]) for r in wires) == numbered_pins(case)
        by_ref = {r["位号"]: r for r in table(project, "production_review.csv")}
        names = ("smt_bom.csv", "hand_assembly.csv", "external_harness.csv")
        tables = [table(project, name) for name in names]
        assert [len(rows) for rows in tables] == groups
        assert sorted(r["位号"] for rows in tables for r in rows) == sorted(by_ref)
        assert all(r == by_ref[r["位号"]] for rows in tables for r in rows)
        changes = {r["位号"]: r for r in table(project, "socket_changes.csv")}
        assert set(changes) == ({"J8"} if key == "2100" else {"J8", "J7", "J10"})
        for ref, change in changes.items():
            assert not by_ref[ref]["候选编号"] and not by_ref[ref]["候选型号"]
            assert change["原间距 mm"] == "5.08" and change["新间距 mm"] == "2.50"
            assert change["脚序变化"] == "不变"
        if key == "2100":
            assert by_ref["J7"]["候选编号"] == "C474952"
        else:
            assert by_ref["C1"]["装配分组"] == "手焊"


def verify_all(package, folder):
    with (folder / "RoboPower_J3_blank.csv").open(encoding="utf-8-sig", newline="") as src:
        expected = [["ref", "device_pin", "device_signal", "board_pin"]]
        expected += [["J3", "", "", str(i)] for i in range(1, 5)]
        assert list(csv.reader(src)) == expected
    with ZipFile(package) as source:
        marker = b'<script id="payload" type="application/json">'
        cases = json.loads(source.read("iframe/index.html").split(marker, 1)[1].split(b"</script>", 1)[0])["cases"]
        verify_board(folder / "RoboPower_current.csv", cases["2000"])
        for key, counts, voltage in [("2100", [30, 11, 6], 29.4), ("2111", [29, 12, 6], 24),
                                     ("4111", [31, 14, 8], 24)]:
            data = json.loads(gzip.decompress(source.read(f"templates/{key}.gz")))
            verify_case(folder / f"RoboPower_{key}.zip", data, key, cases[key], counts, voltage)
    with ZipFile(folder / "RoboPower_plan.zip") as z:
        assert sorted(z.namelist()) == ["design_spec.json", "wiring_plan.csv"]
        assert len(table(z, "wiring_plan.csv")) == 4
    print("已核实当前板 32 个端子脚与板上料号、3 套原生工程的 32 / 32 / 44 个端子脚、各组物料及通用规划")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("检查脚本依赖断言，请关闭 Python 优化模式")
    verify_all(Path(sys.argv[1]), Path(sys.argv[2]))
