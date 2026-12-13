"""JUnit XML parser (pytest --junitxml, gotestsum, Bazel test.xml)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from flaky_detector.models import Run, TestInfo, TestResult, TestStatus
from flaky_detector.parsers import ParseError

_ROOTS = {"testsuite", "testsuites"}


class JUnitParser:
    """Reads one JUnit file as one run.

    JUnit has no place for CI details, so the run is described by <property>
    elements in the first <testsuite>: run_id, commit, branch, attempt,
    build_id, session_id, started_at. Missing ones get defaults: run_id is the
    file name, commit is "unknown", started_at is the file's modified time.
    """

    def can_parse(self, path: Path) -> bool:
        if path.suffix.lower() != ".xml" or not path.is_file():
            return False
        try:
            for _, elem in ET.iterparse(path, events=("start",)):
                return elem.tag in _ROOTS
        except (ET.ParseError, OSError):
            return False
        return False

    def parse(self, path: Path) -> tuple[list[Run], list[TestInfo], list[TestResult]]:
        try:
            root = ET.parse(path).getroot()
        except (ET.ParseError, OSError) as e:
            raise ParseError(f"{path}: {e}") from e
        if root.tag not in _ROOTS:
            raise ParseError(f"{path}: root element is <{root.tag}>, expected <testsuite> or <testsuites>")

        suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
        run = self._make_run(path, suites[0] if suites else root)

        infos: dict[str, TestInfo] = {}
        results: list[TestResult] = []
        seen: Counter[str] = Counter()  # executions of each test so far in this file
        for suite_name, case in _iter_cases(suites):
            name = case.get("name", "")
            suite = case.get("classname") or suite_name
            test_id = f"{suite}::{name}" if suite else name
            infos.setdefault(test_id, TestInfo(test_id=test_id, name=name, suite=suite))
            seen[test_id] += 1
            results.append(
                TestResult(
                    test_id=test_id,
                    run_key=run.key,
                    status=_status(case),
                    attempt=seen[test_id],
                    duration=_float(case.get("time")),
                    message=_message(case),
                )
            )
        return [run], list(infos.values()), results

    def _make_run(self, path: Path, suite: ET.Element) -> Run:
        props = {
            p.get("name", ""): p.get("value", "")
            for p in suite.findall("./properties/property")
        }
        started = props.get("started_at") or suite.get("timestamp")
        return Run(
            run_id=props.get("run_id") or path.stem,
            commit=props.get("commit") or "unknown",
            branch=props.get("branch", ""),
            attempt=_int(props.get("attempt"), default=1),
            build_id=props.get("build_id", ""),
            session_id=props.get("session_id", ""),
            started_at=_parse_time(started) or _mtime(path),
        )


def _iter_cases(suites: list[ET.Element]) -> Iterator[tuple[str, ET.Element]]:
    for suite in suites:
        name = suite.get("name", "")
        for case in suite.findall("testcase"):
            yield name, case
        yield from _iter_cases(suite.findall("testsuite"))


def _status(case: ET.Element) -> TestStatus:
    if case.find("failure") is not None or case.find("error") is not None:
        return TestStatus.FAILED
    if case.find("skipped") is not None:
        return TestStatus.SKIPPED
    return TestStatus.PASSED


def _message(case: ET.Element) -> str:
    for tag in ("failure", "error"):
        el = case.find(tag)
        if el is not None:
            return el.get("message") or (el.text or "").strip()
    return ""


def _float(value: str | None) -> float:
    try:
        return float(value) if value else 0.0
    except ValueError:
        return 0.0


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value else default
    except ValueError:
        return default


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def _mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
