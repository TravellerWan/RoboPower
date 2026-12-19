"""检查体验包能发现模板串位、目录污染、遗漏和误改。"""
from io import BytesIO
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
import zipfile

from trial_package import ROOT, build, check_mapping, check_names, check_page, check_paths, verify
from studio import case_spec


class TrialPackageTest(unittest.TestCase):
    def test_truncated_page(self):
        for data in (b"", b'<script id="payload" type="application/json">{}',
                     b'<script id="payload" type="application/json">{"offline": false}</script>'):
            with self.assertRaises(ValueError):
                check_page(data)

    def test_swapped_template(self):
        case = {"compact": ["J8"]}
        check_mapping("2100", case, case_spec("2", "100"))
        with self.assertRaises(ValueError):
            check_mapping("2100", case, case_spec("2", "010"))
        with self.assertRaises(ValueError):
            check_mapping("2100", case, case_spec("4", "100"))
        with self.assertRaises(ValueError):
            check_mapping("2100", {"compact": ["J7"]}, case_spec("2", "100"))

    def test_bad_archives(self):
        for files in (["../x"], ["/x"], ["foo\\bar"], ["x", "X"], ["foo/./x"], ["foo//x"]):
            with self.subTest(names=files), self.assertRaises(ValueError):
                check_names(files)
            stream = BytesIO()
            with zipfile.ZipFile(stream, "w") as z:
                for name in files:
                    z.writestr(name, b"example")
            # 用原始字节构造反斜杠样本，避免 Windows 写入时提前规范化。
            raw = stream.getvalue().replace(b"foo/bar", b"foo\\bar")
            with zipfile.ZipFile(BytesIO(raw)) as z:
                with self.assertRaises(ValueError):
                    check_paths(z)

    def test_preserve_existing_package(self):
        cache = ROOT / ".cache"
        cache.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=cache) as folder:
            destination = Path(folder) / "existing.zip"
            destination.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                build(destination, b"ignored")
            self.assertEqual(destination.read_bytes(), b"keep")

    def test_release(self):
        package = ROOT / "docs" / "validation" / "RoboPower_D3K2_try.zip"
        self.assertEqual(len(verify(package)), 64)


if __name__ == "__main__":
    unittest.main()
