import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rev_d import FIXED


class TestConnectorTool(unittest.TestCase):
    def test_swap_cli(self):
        root = Path(__file__).resolve().parent
        cache = root / ".cache"
        cache.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=cache) as temp:
            output = Path(temp) / "swap"
            result = subprocess.run([sys.executable, "connector_tool.py", "examples/rev_d.json", str(output),
                                     "--role", "motor", "--field-family", "KF128_4P_5.08_BOARD"],
                                    cwd=root, check=True, capture_output=True, text=True)
            self.assertIn("changed True", result.stdout)
            self.assertTrue((output / "connector_change.json").exists())
            self.assertTrue((output / "design_spec.json").exists())


if __name__ == "__main__":
    unittest.main()
