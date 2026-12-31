"""Offline V3.3 binding and trace regression tests."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smart200_mcp.bindings import check

HEADER = ("#company: Siemens\n#version: V03.03.00.01_00.00\n"
          "Variable Name,Data Type,Initial Value,Retain,Bind,Address,Comment,\n")
A = "Ready,BOOL,0,0,1,V700.1,Ready,\n"
B = "Speed,INT,0,0,1,VW732,Speed,\n"
TRACE = ("<root><variableNum>1</variableNum><variables><variableName>Ready</variableName>"
         "<index>0</index><bAddress>0</bAddress><address>V700.1</address>"
         "<anyType>1</anyType></variables></root>")


class BindingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.tables = [self.write("a.csv", HEADER + A), self.write("b.csv", HEADER + B)]

    def write(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding="utf-8-sig")
        return path

    def test_split_and_normalised(self):
        rows = B.replace("INT,0", "INT,+0") + A.replace("BOOL,0", "BOOL,OFF")
        result = check(self.tables, [self.write("read.csv", HEADER + rows)], self.write("trace.xml", TRACE))
        self.assertTrue(result["valid"], result)
        self.assertEqual(result["trace_signals"], 1)

    def test_drift(self):
        for rows in (B, A + B + A.replace("Ready", "Other"), A.replace("V700", "V701") + B,
                     A + B.replace("INT,0", "INT,1"), A.replace("0,0,1", "0,1,1") + B,
                     A + B.replace("INT", "WORD"), A.replace(",1,V", ",0,V") + B):
            with self.subTest(rows=rows):
                self.assertFalse(check(self.tables, [self.write("read.csv", HEADER + rows)])["valid"])

    def test_invalid_tables(self):
        for content in (HEADER, HEADER + A + A, "bad", HEADER + "Ready,BOOL"):
            with self.assertRaises(ValueError):
                check([self.write("bad.csv", content)])

    def test_trace_drift(self):
        for old, new in (("Ready", "Stale"), ("700", "701"), ("Type>1", "Type>4"),
                         ("Num>1", "Num>2"), ("index>0", "index>2"), ("Address>0", "Address>1")):
            path = self.write("trace.xml", TRACE.replace(old, new))
            self.assertFalse(check(self.tables, trace_path=path)["valid"])


if __name__ == "__main__":
    unittest.main()
