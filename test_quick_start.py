import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import quick_start


class QuickStartTests(unittest.TestCase):
    def test_review_packages_are_sorted_newest_first(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            older = output / "older"
            newer = output / "newer"
            older.mkdir()
            newer.mkdir()
            older_manifest = older / "manifest.json"
            newer_manifest = newer / "manifest.json"
            older_manifest.write_text("{}", encoding="utf-8")
            newer_manifest.write_text("{}", encoding="utf-8")
            os.utime(older_manifest, (100, 100))
            os.utime(newer_manifest, (200, 200))
            with patch.object(quick_start, "OUT", output):
                packages = quick_start.review_packages()
            self.assertEqual(packages, [newer, older])

    def test_project_files_include_review_and_simple_output_layouts(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            review_project = output / "review" / "project"
            simple_project = output / "simple"
            review_project.mkdir(parents=True)
            simple_project.mkdir()
            review_file = review_project / "Board.eprj3"
            simple_file = simple_project / "Board.eprj3"
            review_file.touch()
            simple_file.touch()
            with patch.object(quick_start, "OUT", output):
                projects = quick_start.project_files()
            self.assertEqual(set(projects), {review_file, simple_file})

    def test_output_name_is_timestamped_and_never_reuses_existing_path(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            timestamp = datetime(2026, 12, 19, 11, 0, 0)
            first = output / "dual_rev_d2_review_20261219_110000"
            first.mkdir()
            with patch.object(quick_start, "OUT", output):
                destination = quick_start.next_output_path(timestamp)
            self.assertEqual(destination.name, first.name + "_2")
            self.assertFalse(destination.exists())

    def test_build_command_uses_selected_spec_and_rev_d(self):
        spec = Path("examples") / "custom.json"
        destination = Path("out") / "custom_review"
        command = quick_start.build_review_command(spec, destination)
        self.assertEqual(command[1], str(quick_start.ROOT / "build_review.py"))
        self.assertEqual(command[2], str(destination))
        self.assertEqual(command[3:5], ["--revision", "D"])
        self.assertEqual(command[5:], ["--spec", str(spec)])

    def test_pythonw_builds_use_the_matching_console_interpreter(self):
        with tempfile.TemporaryDirectory() as temp:
            pythonw = Path(temp) / "pythonw.exe"
            python = Path(temp) / "python.exe"
            pythonw.touch()
            python.touch()
            with patch.object(quick_start.sys, "executable", str(pythonw)):
                self.assertEqual(quick_start.python_console_executable(), str(python))

    def test_default_rev_d_config_passes_lightweight_preflight(self):
        spec = quick_start.validate_rev_d_spec(quick_start.DEFAULT_SPEC)
        self.assertEqual(spec["branches"], 2)
        self.assertEqual(spec["pinout"], ["VCC", "GND", "CAN_L", "CAN_H"])

    def test_rev_d_preflight_rejects_unsupported_branch_count(self):
        import json

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "quad.json"
            spec = json.loads(quick_start.DEFAULT_SPEC.read_text(encoding="utf-8"))
            spec["branches"] = 4
            path.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "只支持双路"):
                quick_start.validate_rev_d_spec(path)

    def test_eda_preflight_accepts_connected_matching_cli(self):
        response = {"ok": True, "value": {"connected": True, "versionMatch": True}}
        process = type("Process", (), {"stdout": json.dumps(response).encode(), "stderr": b"", "returncode": 0})()
        with patch.object(quick_start.subprocess, "run", return_value=process):
            ready, message = quick_start.check_eda("lceda-pro")
        self.assertTrue(ready)
        self.assertIn("已连接", message)

    def test_eda_preflight_explains_disconnected_editor(self):
        response = {"ok": True, "value": {"connected": False, "versionMatch": True}}
        process = type("Process", (), {"stdout": json.dumps(response).encode(), "stderr": b"", "returncode": 0})()
        with patch.object(quick_start.subprocess, "run", return_value=process):
            ready, message = quick_start.check_eda("lceda-pro")
        self.assertFalse(ready)
        self.assertIn("还没有连接", message)


if __name__ == "__main__":
    unittest.main()
