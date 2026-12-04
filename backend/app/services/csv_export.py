"""Shared CSV building for every export (activity log, reports)."""
import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any


def cell(value: Any) -> str:
    """CSV cell. Values starting with = + - @ are prefixed so spreadsheets never treat them as formulas."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def build(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    """CSV text (with a BOM so Excel reads UTF-8). Every cell is formula-safe."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    for r in rows:
        w.writerow([cell(x) for x in r])
    return "﻿" + out.getvalue()
