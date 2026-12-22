"""Offline checks for the V3.3 compatibility boundary."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smart200_mcp import autoflow, engine, paths, ui, ui_files


class Compatibility(unittest.TestCase):
    def test_version_gate(self):
        for version in ("V03.03.00.01", None):
            with patch.object(paths, "file_version", return_value=version), \
                    patch.object(paths, "mwsmart", return_value="MWSmartV3.exe"):
                self.assertTrue(paths.native_issue("MWSmartV3.exe"))
                self.assertEqual(paths.check(), [paths.native_issue("MWSmartV3.exe")])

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


class OfflineCompile(unittest.TestCase):
    result = ["Compiling Program Block...", "Total Errors: 0, Total Warnings: 0"]

    def setUp(self):
        def mock(obj, name):
            ctx = patch.object(obj, name)
            self.addCleanup(ctx.stop)
            return ctx.start()
        self.session = mock(ui_files, "_Session").return_value
        self.session.pid = 42
        self.session.hwnd = 10
        self.session._dialog.return_value = None
        self.session._menus.return_value = []
        self.gui = mock(ui, "win32gui")
        self.gui.GetForegroundWindow.return_value = 10
        self.gui.IsIconic.return_value = False
        self.buttons = mock(ui, "window").return_value.descendants
        self.button = self.buttons.return_value[0]
        self.button.window_text.return_value = "Compile"
        self.button.element_info.process_id = 42
        self.buttons.return_value = [self.button]
        self.output = mock(ui, "output_lines")
        self.output.side_effect = [[], self.result, self.result]
        mock(ui, "time").monotonic.side_effect = [0, 1, 11]

    def build(self):
        return ui.compile_project(True, r"C:\test.smartV3")

    def test_stop_button_or_changed_label(self):
        for labels in (["STOP"], ["Compile", "STOP"]):
            self.button.window_text.side_effect = labels
            self.assertRaises(ui.UiError, self.build)
        self.button.invoke.assert_not_called()

    def test_focus_lost_before_invoke(self):
        self.gui.GetForegroundWindow.side_effect = [10, 11]
        self.assertRaises(ui.UiError, self.build)
        self.button.invoke.assert_not_called()

    def test_wrong_project(self):
        self.session._check_project.side_effect = ui.UiError("wrong project")
        self.assertRaises(ui.UiError, self.build)
        self.button.invoke.assert_not_called()

    def test_modal_after_invoke(self):
        self.session._dialog.side_effect = [None, None, 123]
        self.assertRaises(ui.UiError, self.build)
        self.button.invoke.assert_called_once()
        self.gui.PostMessage.assert_not_called()

    def test_unchanged_totals(self):
        self.output.side_effect = [self.result, self.result]
        self.assertFalse(self.build()["verified"])

    def test_fresh_build(self):
        report = self.build()
        self.assertTrue(report["verified"] and report["ok"])
        self.button.invoke.assert_called_once()

    def test_failed_build(self):
        failed = ["Compiling Program Block...", "Total Errors: 2, Total Warnings: 1"]
        self.output.side_effect = [[], failed, failed]
        report = self.build()
        self.assertFalse(report["ok"])
        self.assertEqual((report["errors"], report["warnings"]), (2, 1))

    def test_import_or_incomplete_output(self):
        for lines in (self.result[1:], self.result[:1], ["Invalid network", *self.result],
                      self.result * 2, ["Import was Successful", *self.result]):
            self.assertIsNone(ui._build_totals(lines))

    def test_optional_inputs(self):
        data = (b"// FBCALL MC_Stop, #X, Dynamic_Default.Default_Jerk\n"
                b"FBCALL MC_Halt, #H, Axis, Go, Axis.Axis_Config.Dynamic_Default.Default_Decel, 0.0\n"
                b"FBCALL MC_Stop, #S, Axis, Go, 500.0, Axis.Axis_Config.Dynamic_Default.Default_Jerk")
        checks = ui_files._dynamic_inputs(data)
        self.assertEqual([(x["instance"], x["defaults"]) for x in checks],
                         [("#H", ["Default_Decel"]), ("#S", ["Default_Jerk"])])


class UiFiles(unittest.TestCase):
    SBR = ("SUBROUTINE_BLOCK Test:SBR17\nTITLE=Test\nBEGIN\nNetwork 1\n"
           "\tLD     M10.0\n\t=      M10.2\nEND_SUBROUTINE_BLOCK\n")
    MAIN = "ORGANIZATION_BLOCK MAIN:OB1\nBEGIN\nNetwork 1\nEND_ORGANIZATION_BLOCK\n"
    SUCCESS = ["Total Errors: 0, Total Warnings: 0", "Import was Successful"]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "input.awl"
        self.source.write_text(self.SBR, encoding="utf-8")
        self.project = self.root / "Mcp Test.smartV3"
        self.project.write_bytes(b"original")

    def test_all_file_tools_require_confirmation(self):
        with patch.object(ui, "find_app") as find:
            for fn, target in ((ui_files.import_awl, self.source),
                               (ui_files.export_awl, self.root / "out.awl"),
                               (ui_files.save_as, self.root / "out.smartV3")):
                with self.assertRaisesRegex(ui.UiError, "confirm=True"):
                    fn(self.project, target)
            find.assert_not_called()

    def test_protect_files_and_reject_invalid_paths(self):
        with patch.object(ui, "find_app") as find:
            for target in (self.source, "relative.awl", self.project, self.root / "missing" / "a.awl"):
                with self.assertRaises(ui.UiError):
                    ui_files.export_awl(self.project, target, confirm=True)
            with self.assertRaises(ui.UiError):
                ui_files.save_as(self.project, self.project, confirm=True)
            find.assert_not_called()
        self.assertEqual(self.project.read_bytes(), b"original")
        self.assertEqual(self.source.read_text(encoding="utf-8"), self.SBR)

    def test_match_folder_and_title(self):
        title = "Mcp Test - STEP 7-Micro/WIN SMART V3"
        root = f"Mcp Test ({self.root})"
        self.assertTrue(ui_files._project_matches(title, [root], self.project))
        self.assertFalse(ui_files._project_matches(title, [root], self.root / "other" / self.project.name))
        self.assertFalse(ui_files._project_matches("Other - STEP 7", [root], self.project))

    def test_main_requires_separate_approval_even_in_bundle(self):
        data = (self.SBR + self.MAIN).encode("utf-8-sig")
        self.source.write_bytes(data)
        with patch.object(ui, "find_app") as find:
            with self.assertRaisesRegex(ui.UiError, "replace_program=True"):
                ui_files.import_awl(self.project, self.source, confirm=True)
            find.assert_not_called()
        blocks, staged = ui_files._source(self.source, replace_program=True)
        self.assertEqual([b["id"] for b in blocks], ["SBR17", "OB1"])
        self.assertEqual(staged, (self.SBR + self.MAIN).replace("\n", "\r\n").encode("ascii"))
        self.assertEqual(self.source.read_bytes(), data)

    def test_chinese_names_rejected_before_ui(self):
        self.source.write_text(self.SBR.replace("Test:", "条件检查:"), encoding="utf-8")
        with patch.object(ui, "find_app") as find:
            with self.assertRaisesRegex(ui.UiError, "中文块名"):
                ui_files.import_awl(self.project, self.source, confirm=True)
            with self.assertRaisesRegex(ui.UiError, "中文工程名"):
                ui_files.save_as(self.project, self.root / "Mcp测试.smartV3", confirm=True)
            find.assert_not_called()

    def test_ansi_comments_roundtrip_when_representable(self):
        try:
            encoded = "测试程序段".encode("mbcs")
        except UnicodeEncodeError:
            self.skipTest("Chinese text unavailable in the system code page")
        if encoded.decode("mbcs") != "测试程序段":
            self.skipTest("Lossy system code page")
        source = self.root / "程序.awl"
        text = self.SBR.replace("TITLE=Test", "TITLE=测试程序段")
        source.write_bytes(text.encode("utf-8-sig"))
        blocks, data = ui_files._source(source, False)
        self.assertEqual(blocks[0]["name"], "Test")
        self.assertEqual(data.decode("mbcs"), text.replace("\n", "\r\n"))
        source.write_bytes(data)
        self.assertEqual(ui_files._source(source, False)[1], data)

    @patch.object(ui_files, "_Session")
    def test_save_as_detects_source_change(self, factory):
        dest = self.root / "copy.smartV3"
        session = factory.return_value
        session.path = self.project

        def change_source(command, path):
            path.write_bytes(b"\0" * 4 + b"R03.03.00.00" + b"\0" * 32)
            self.project.write_bytes(b"overwritten")

        session.file_action.side_effect = change_source
        with self.assertRaisesRegex(ui.UiError, "原工程"):
            ui_files.save_as(self.project, dest, confirm=True)

    @patch.object(ui_files, "_Session")
    def test_export_rejects_wrong_pou(self, factory):
        dest = self.root / "test.awl"
        session = factory.return_value
        session.pous.return_value = [({"id": "SBR17", "name": "Test"}, object())]
        session.file_action.return_value = None

        def wrong_block(command, path, dependencies):
            path.write_bytes(self.MAIN.encode("ascii"))

        session.file_action.side_effect = wrong_block
        with self.assertRaisesRegex(ui.UiError, "不符"):
            ui_files.export_awl(self.project, dest, "SBR17", confirm=True)

    def test_reject_unsupported_or_truncated_pous(self):
        for text in ("", "TYPE Example\nEND_TYPE", self.MAIN.replace("MAIN", "Test"),
                     self.SBR + self.SBR, self.SBR + self.MAIN.split("END_")[0],
                     self.SBR.replace("SBR17", "FB17"), self.MAIN.replace("MAIN:OB1", "Other:OB01"),
                     self.SBR.replace("END_SUBROUTINE", "END_FUNCTION")):
            with self.subTest(text=text), self.assertRaises(ui.UiError):
                ui_files._blocks(text)

    def test_id_reassignment_and_false_import_success(self):
        src = ui_files._blocks(self.SBR)
        actual = [{"name": "Test", "id": "SBR1"}]
        report = ui_files._import_report(src, actual, self.SUCCESS)
        self.assertTrue(report["ok"])
        self.assertFalse(report["compiled"] or report["saved"])
        self.assertEqual(report["blocks"], [{"name": "Test", "requested_id": "SBR17",
                                             "assigned_id": "SBR1"}])
        for lines in (["Import was Successful"], ["Total Errors: 0, Total Warnings: 0"],
                      ["Total Errors: 1, Total Warnings: 0", "Import was Successful"],
                      ["Network 1, line 2, ERROR 33: undefined operand", *self.SUCCESS],
                      [*self.SUCCESS, "Invalid network"], [*self.SUCCESS, "Import Failed."]):
            self.assertFalse(ui_files._import_report(src, actual, lines)["ok"])
        self.assertFalse(ui_files._import_report(src, actual, self.SUCCESS, "conflict")["ok"])
        self.assertFalse(ui_files._import_report(src, [], self.SUCCESS)["ok"])
        self.assertFalse(ui_files._import_report(src, [{"name": "Test", "id": "FB1"}], self.SUCCESS)["ok"])

    def test_busy_window_is_not_reused(self):
        with ui._ui_lock, patch.object(ui, "find_app") as find:
            with self.assertRaises(ui.UiError):
                ui_files.save_as(self.project, self.root / "new.smartV3", confirm=True)
            find.assert_not_called()


if __name__ == "__main__":
    unittest.main()
