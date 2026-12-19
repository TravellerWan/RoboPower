"""让两套解析器在同一份新生成的板上核对每个脚和每段线。"""
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from draft import CACHE, draft_files
from pcb_geometry import read_board
from studio import case_spec
from studio_evidence import ROOT, review_board, review_data


class ReviewEvidence(unittest.TestCase):
    def test_catalog(self):
        d = review_data()
        self.assertEqual(len(d["specs"]), 23)
        self.assertEqual(d["specs"]["C1"]["额定电压"], "100V")
        self.assertEqual(d["specs"]["R8"]["功率"], "2W")
        self.assertEqual(len({v["code"] for v in d["catalog"]}), len(d["catalog"]))
        self.assertNotIn("3D Model", json.dumps(d))

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js 执行两套读取器交叉复核")
    def test_native_agreement(self):
        CACHE.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=CACHE) as temp:
            for mask in ("000", "111"):
                folder = Path(temp) / mask
                draft_files(folder, case_spec("2", mask))
                doc, = (folder / "project").rglob("*.epcb2")
                result = subprocess.run(["node", "-e", """
const fs=require("node:fs"),read=require("./studio/board_reader.js");
const raw=read(fs.readFileSync(process.argv[1],"utf8")),mini=read(fs.readFileSync(0,"utf8"));
require("node:assert/strict").deepEqual([raw.parts,raw.layout],[mini.parts,mini.layout]);
console.log(JSON.stringify(raw));
""", str(doc)], cwd=ROOT, input=review_board(folder).encode("utf8"), capture_output=True, check=True, timeout=15)
                parsed = json.loads(result.stdout)
                board = read_board(folder)
                self.assertEqual(len(parsed["parts"]), len(board.components))
                self.assertEqual(sum(len(p["pins"]) for p in parsed["parts"]), 118)
                for part in parsed["parts"]:
                    for pin in part["pins"]:
                        pad = board.pads[part["ref"] + "-" + pin["no"]]
                        self.assertEqual(pin["net"], pad[4])
                        for value, key in zip([*pad[:4], pad[-1]], ["x", "y", "w", "h", "drill"]):
                            self.assertAlmostEqual(value, pin[key], delta=.00015)
                tracks = [c for c in board.pieces if c.kind == "track"]
                for rail, row in zip(tracks, parsed["layout"]["tracks"], strict=True):
                    self.assertEqual([rail.layer, rail.net], row[:2])
                    a, b = sorted((rail.a, rail.b))
                    for x, y in zip([*a, *b, 2*rail.radius], row[2:], strict=True):
                        self.assertAlmostEqual(x, y, delta=.00015)


if __name__ == "__main__":
    unittest.main()
