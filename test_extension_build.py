"""复查实际交付的嘉立创扩展，核对入口与模板，检查错误替换和重复写入。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from extension_build import ROOT, TRIAL, build, check_extension, read_page


class ExtensionPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".cache").mkdir(exist_ok=True)
        cls.release = ROOT / "docs" / "validation" / "robopower.eext"
        cls.page = read_page(TRIAL)

    def test_release(self):
        self.assertEqual(len(check_extension(self.release, self.page)), 64)
        with ZipFile(self.release) as z:
            manifest = json.loads(z.read("extension.json"))
            self.assertRegex(manifest["uuid"], "^[a-z0-9]{32}$")
            self.assertEqual(len([f for f in z.namelist() if f.startswith("templates/")]), 16)
            self.assertEqual(manifest["entry"], "./dist/index")
            html = z.read("iframe/index.html")
            for forbidden in (b"127.0.0.1", b"localhost", b"parent.eda", b"<script src=", b"/* DATA */",
                              b"/* STYLE */", b"/* SCRIPT */", b"setDocumentSource(", b"openProject("):
                self.assertNotIn(forbidden, html)
            self.assertIn(b"edaEsbuildExportName", z.read("dist/index.js"))

    def test_build_no_overwrite(self):
        with TemporaryDirectory(dir=ROOT / ".cache") as directory:
            path = Path(directory) / "new.eext"
            digest = build(path, self.page)
            self.assertEqual(len(digest), 64)
            with self.assertRaises(FileExistsError):
                build(path, self.page)
            with ZipFile(path, "a") as z:
                z.writestr("other.txt", b"not a release file")
            with self.assertRaises(ValueError):
                check_extension(path, self.page)


if __name__ == "__main__":
    unittest.main()
