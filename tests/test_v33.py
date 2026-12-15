"""Offline checks for the V3.3 compatibility boundary."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smart200_mcp import autoflow, engine, paths, ui


class Compatibility(unittest.TestCase):
    def test_version_gate(self):
        for version in ("V03.03.00.01", None):
            with patch.object(paths, "file_version", return_value=version):
                self.assertTrue(paths.native_issue("MWSmartV3.exe"))

    @patch.object(paths, "mwsmart", return_value="MWSmartV3.exe")
    @patch.object(paths, "file_version", return_value="V03.03.00.01")
    @patch.object(engine.subprocess, "Popen")
    def test_rejection_preserves_files(self, popen, *_):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder, "test.smartV3")
            project.write_bytes(b"project")
            output = Path(folder, "existing.awl")
            output.write_bytes(b"original")
            for export in (engine.export_blocks, engine.compile_and_export):
                with self.assertRaises(engine.EngineError):
                    export(str(project), {"MAIN": str(output)})
                self.assertEqual(output.read_bytes(), b"original")
            with self.assertRaises(engine.EngineError):
                autoflow.set_symbols(str(project), {"Test": "I0.0"})
            self.assertEqual(set(Path(folder).iterdir()), {project, output})
            self.assertEqual(project.read_bytes(), b"project")
            popen.assert_not_called()

    def test_compile_requires_confirmation(self):
        with patch.object(ui, "find_app") as find:
            with self.assertRaises(ui.UiError):
                ui.compile_project()
            find.assert_not_called()


if __name__ == "__main__":
    unittest.main()
