"""Offline regression checks for native table readback and text diagnosis."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from smart200_mcp.table_readback import compare
from smart200_mcp.text_encoding import diagnose


def write_table(path, records):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerows([
            ["#company: Siemens"],
            ["#version: V03.03.00.01_00.00"],
            ["Variable Name", "Data Type", "Address", "Comment", ""],
            *[(*row, "") for row in records],
        ])


class TableReadbackTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.expected = Path(directory.name) / "expected.csv"
        self.actual = Path(directory.name) / "readback.csv"
        self.rows = [
            ("CPU_Input0", "BOOL", "I0.0", ""),
            ("CPU_Output0", "BOOL", "Q0.0", "Test output, first channel"),
            ("Always_On", "BOOL", "SM0.0", "Always on | 常开\nSecond line"),
        ]
        write_table(self.expected, self.rows)

    def test_reordered_rows_and_multiline_bilingual_comment_match(self):
        write_table(self.actual, reversed(self.rows))
        result = compare(self.expected, self.actual)
        self.assertTrue(result["matches"])
        self.assertEqual(result["readback_rows"], 3)
        self.assertEqual(result["suspect_field_count"], 0)

    def test_wrong_io_address_and_comment_loss_are_reported(self):
        rows = self.rows.copy()
        rows[0] = ("CPU_Input0", "BOOL", "I0.1", "")
        rows[2] = ("Always_On", "BOOL", "SM0.0", "Always on | ??")
        write_table(self.actual, rows)
        result = compare(self.expected, self.actual)
        self.assertFalse(result["matches"])
        self.assertEqual({item["field"] for item in result["differences"]}, {"address", "comment"})
        self.assertEqual(result["suspect_fields"][0]["name"], "Always_On")

    def test_comments_can_be_ignored_without_hiding_loss_markers(self):
        write_table(self.actual, [*self.rows[:2], ("Always_On", "BOOL", "SM0.0", "Always on | ??")])
        result = compare(self.expected, self.actual, compare_comments=False)
        self.assertTrue(result["matches"])
        self.assertEqual(result["suspect_field_count"], 1)

    def test_duplicate_names_are_rejected_case_insensitively(self):
        write_table(self.actual, [*self.rows, ("cpu_input0", "BOOL", "I0.1", "")])
        with self.assertRaisesRegex(ValueError, "duplicate variable"):
            compare(self.expected, self.actual)

    def test_malformed_unquoted_line_is_rejected(self):
        write_table(self.actual, self.rows)
        with self.actual.open("a", encoding="utf-8", newline="") as stream:
            stream.write("INT,Unexpected continuation line,\r\n")
        with self.assertRaisesRegex(ValueError, "malformed native variable row"):
            compare(self.expected, self.actual)


class TextDiagnosisTests(unittest.TestCase):
    def test_matching_ladder_text_and_loss_are_different_results(self):
        with patch("smart200_mcp.text_encoding._windows_code_pages", return_value=None):
            result = diagnose("切割长度", "ÇÐ¸î³¤¶È")
            self.assertEqual(
                result["comparison"]["matches"], ["gbk_bytes_read_as_windows_1252"]
            )
            self.assertIn("not measured", result["scope"])
            result = diagnose("汇总错误字", "?????")
            self.assertEqual(
                result["comparison"]["matches"], ["windows_1252_question_mark_replacement"]
            )

    def test_ascii_agreement_is_not_proof_of_a_code_page(self):
        with patch("smart200_mcp.text_encoding._windows_code_pages", return_value=None):
            result = diagnose("cutLength", "cutLength")
            self.assertTrue(result["comparison"]["same_text"])
            self.assertEqual(result["comparison"]["matches"], [])

    def test_requires_an_exact_pair_when_comparing_text(self):
        with self.assertRaisesRegex(ValueError, "Provide both"):
            diagnose(expected_text="切割长度")


if __name__ == "__main__":
    unittest.main()
