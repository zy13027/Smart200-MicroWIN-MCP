"""Read-only checks for bound SMART V3.3 global tables and symbolic traces."""
import csv
from pathlib import Path
import xml.etree.ElementTree as ET

_HEADER = "Variable Name,Data Type,Initial Value,Retain,Bind,Address,Comment,".split(",")
_TRACE_TYPES = {"BOOL": "1", "WORD": "4", "REAL": "8"}


def _table(paths, errors):
    tags = {}
    for path in paths:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            if (next(rows, []) != ["#company: Siemens"]
                    or not (next(rows, []) or [""])[0].startswith("#version: V03.03.")):
                raise ValueError(f"{path}: missing Siemens metadata")
            if next(rows, []) != _HEADER:
                raise ValueError(f"{path}: expected SMART global variable table")
            count = 0
            for row in rows:
                if not row:
                    continue
                if len(row) != 8 or row[-1]:
                    raise ValueError(f"{path}:{rows.line_num}: invalid global variable row")
                name, kind, initial, retain, bind, address, _, _ = row
                key = name.strip().casefold()
                if not key or key in tags:
                    raise ValueError(f"{path}:{rows.line_num}: missing or duplicate name {name}")
                if bind != "1" or not address.strip() or not kind.strip():
                    errors.append(f"{name}: expected a typed, bound address")
                if not initial.strip() or retain not in ("0", "1"):
                    errors.append(f"{name}: check initial value and retain flag")
                if kind == "BOOL":
                    initial = {"OFF": "0", "ON": "1"}.get(initial.upper(), initial)
                elif kind in ("INT", "DINT") and initial.startswith("+") and initial[1:].isdigit():
                    initial = initial[1:]
                tags[key] = (kind, initial, retain, bind, address.upper())
                count += 1
            if not count:
                raise ValueError(f"{path}: empty table")
    return tags


def check(table_paths, readback_paths=None, trace_path=None):
    if not table_paths:
        raise ValueError("Supply at least one global table CSV")
    errors, warnings = [], []
    tags = _table(table_paths, errors)
    actual = tags
    if readback_paths:
        actual = _table(readback_paths, errors)
        for key in sorted(tags.keys() | actual.keys()):
            if key not in actual:
                errors.append(f"{key}: missing from readback")
            elif key not in tags:
                errors.append(f"{key}: unexpected in readback")
            else:
                for field, expected, found in zip(_HEADER[1:6], tags[key], actual[key]):
                    if expected != found:
                        errors.append(f"{key} {field}: expected {expected}, found {found}")
    signals = []
    if trace_path:
        root = ET.parse(trace_path).getroot()
        signals = root.findall("variables")
        if root.tag != "root" or not signals or root.findtext("variableNum") != str(len(signals)):
            errors.append("Invalid trace root or signal count")
        for index, signal in enumerate(signals):
            name = signal.findtext("variableName", "").strip()
            if signal.findtext("index") != str(index) or signal.findtext("bAddress") != "0":
                errors.append(f"Signal {index}: expected ordered symbolic binding")
            tag = actual.get(name.casefold())
            if tag is None:
                errors.append(f"Signal {index}: unknown symbol {name}")
                continue
            if signal.findtext("address", "").upper() != tag[4]:
                errors.append(f"{name}: trace address differs from {tag[4]}")
            if tag[0] not in _TRACE_TYPES:
                warnings.append(f"{name}: unverified trace type for {tag[0]}")
            elif signal.findtext("anyType") != _TRACE_TYPES[tag[0]]:
                errors.append(f"{name}: trace type differs from {tag[0]}")
    return {"valid": not errors, "tags": len(tags), "readback_tags": len(actual) if readback_paths else None,
            "trace_signals": len(signals), "errors": errors, "warnings": warnings}
