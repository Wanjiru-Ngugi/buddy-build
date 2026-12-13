"""Pluggable result parsers.

A parser is any object with `can_parse(path)` and `parse(path)`. It does not
inherit from anything: `ResultParser` is a Protocol, so a type checker accepts
any class that has these two methods (structural typing).

To add a format: write a class that fits the protocol and call `register_parser`.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from flaky_detector.models import Run, TestInfo, TestResult


class ParseError(Exception):
    """A file looked like the right format but could not be read."""


class ResultParser(Protocol):
    def can_parse(self, path: Path) -> bool:
        """Cheap check whether this parser understands the file."""
        ...

    def parse(self, path: Path) -> tuple[list[Run], list[TestInfo], list[TestResult]]:
        """Read one file. Returns the run(s), the tests seen, and their results."""
        ...


_PARSERS: list[ResultParser] = []


def register_parser(parser: ResultParser) -> None:
    """Add a parser. Parsers are tried in the order they were registered."""
    _PARSERS.append(parser)


def get_parser(path: Path) -> ResultParser | None:
    for parser in _PARSERS:
        if parser.can_parse(path):
            return parser
    return None


def parse_paths(
    paths: Iterable[Path],
) -> tuple[dict[str, Run], dict[str, TestInfo], list[TestResult]]:
    """Parse files and folders (folders are searched for *.xml).

    Returns runs keyed by Run.key, tests keyed by test id, and all results.
    Files no parser understands are skipped.
    """
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(sorted(p.rglob("*.xml")))
        else:
            files.append(p)

    runs: dict[str, Run] = {}
    infos: dict[str, TestInfo] = {}
    results: list[TestResult] = []
    for f in files:
        parser = get_parser(f)
        if parser is None:
            continue
        file_runs, file_infos, file_results = parser.parse(f)
        runs.update({r.key: r for r in file_runs})
        infos.update({i.test_id: i for i in file_infos})
        results.extend(file_results)
    return runs, infos, results


# Register the built-in parsers. Import last: junit.py imports names from this module.
from flaky_detector.parsers.junit import JUnitParser  # noqa: E402

register_parser(JUnitParser())
