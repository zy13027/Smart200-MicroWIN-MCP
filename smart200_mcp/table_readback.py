"""Compare native Micro/WIN SMART V3.3 I/O and system variable exports."""

import csv
from pathlib import Path


FIELDS = ("name", "data_type", "address", "comment")
DETAIL_LIMIT = 20
NAME_COLUMNS = ("Variable Name", "Variable", "Name")


def _read(path):
    rows_by_name = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        company = next(rows, [])
        version = next(rows, [])
        if company != ["#company: Siemens"] or len(version) != 1 or not version[0].startswith(
            "#version: V03.03."
        ):
            raise ValueError(f"{path}: expected Siemens V3.3 export metadata")
        header = next(rows, [])
        if header[-1:] == [""]:
            header.pop()
        if not header or header[0] not in NAME_COLUMNS or header[1:] != [
            "Data Type", "Address", "Comment"
        ]:
            raise ValueError(f"{path}: expected an I/O or system variable CSV, not a user GVT")
        for row in rows:
            if not row:
                continue
            if len(row) == 5 and row[-1] == "":
                row.pop()
            if len(row) != 4 or not all(value.strip() for value in row[:3]):
                raise ValueError(f"{path}:{rows.line_num}: malformed native variable row")
            name, data_type, address, comment = row
            key = name.casefold()
            if key in rows_by_name:
                raise ValueError(f"{path}:{rows.line_num}: duplicate variable {name!r}")
            rows_by_name[key] = (
                name, data_type, address, comment.replace("\r\n", "\n").replace("\r", "\n"),
            )
    if not rows_by_name:
        raise ValueError(f"{path}: empty I/O or system variable table")
    return version[0].removeprefix("#version: "), rows_by_name


def compare(expected_path, readback_path, compare_comments=True):
    expected_version, expected = _read(expected_path)
    readback_version, actual = _read(readback_path)
    compared_fields = FIELDS if compare_comments else FIELDS[:-1]
    differences = []
    for key in sorted(expected.keys() | actual.keys()):
        if key not in expected:
            differences.append({"name": actual[key][0], "kind": "unexpected"})
        elif key not in actual:
            differences.append({"name": expected[key][0], "kind": "missing"})
        else:
            for field, planned, observed in zip(compared_fields, expected[key], actual[key]):
                if planned != observed:
                    differences.append({
                        "name": expected[key][0], "kind": "changed", "field": field,
                        "expected": planned, "actual": observed,
                    })
    suspect = []
    for row in actual.values():
        for field, value in zip(FIELDS, row):
            marker = "??" if field == "comment" else "?"
            if marker in value or "\ufffd" in value:
                suspect.append({"name": row[0], "field": field, "text": value})
    return {
        "matches": not differences,
        "expected_version": expected_version,
        "readback_version": readback_version,
        "expected_rows": len(expected),
        "readback_rows": len(actual),
        "compared_fields": compared_fields,
        "difference_count": len(differences),
        "differences": differences[:DETAIL_LIMIT],
        "suspect_field_count": len(suspect),
        "suspect_fields": suspect[:DETAIL_LIMIT],
    }
