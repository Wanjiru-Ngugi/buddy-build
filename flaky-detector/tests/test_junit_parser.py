from pathlib import Path

import pytest

from flaky_detector.models import TestStatus
from flaky_detector.parsers import ParseError, get_parser, parse_paths
from flaky_detector.parsers.junit import JUnitParser

XML = """<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest" timestamp="2026-12-01T10:00:00Z">
    <properties>
      <property name="run_id" value="42"/>
      <property name="commit" value="abc123"/>
      <property name="branch" value="main"/>
      <property name="attempt" value="2"/>
    </properties>
    <testcase classname="tests.test_a" name="test_ok" time="0.5"/>
    <testcase classname="tests.test_a" name="test_bad" time="0.1">
      <failure message="boom">trace</failure>
    </testcase>
    <testcase classname="tests.test_a" name="test_skip"><skipped message="later"/></testcase>
    <testcase name="test_no_class"><error message="crashed"/></testcase>
    <testcase classname="tests.test_a" name="test_retry"><failure message="first try"/></testcase>
    <testcase classname="tests.test_a" name="test_retry"/>
  </testsuite>
</testsuites>
"""


@pytest.fixture
def report(tmp_path) -> Path:
    p = tmp_path / "report.xml"
    p.write_text(XML)
    return p


def test_can_parse(report, tmp_path):
    assert JUnitParser().can_parse(report)
    other = tmp_path / "page.xml"
    other.write_text("<html></html>")
    assert not JUnitParser().can_parse(other)
    assert not JUnitParser().can_parse(tmp_path / "missing.xml")
    broken = tmp_path / "broken.xml"
    broken.write_text("<testsuite")
    assert not JUnitParser().can_parse(broken)


def test_run_details_come_from_properties(report):
    (run,), _, _ = JUnitParser().parse(report)
    assert (run.run_id, run.commit, run.branch, run.attempt) == ("42", "abc123", "main", 2)
    assert run.key == "42#2"
    assert run.started_at.year == 2026


def test_run_defaults_without_properties(tmp_path):
    p = tmp_path / "plain.xml"
    p.write_text('<testsuite name="s"><testcase name="t"/></testsuite>')
    (run,), _, _ = JUnitParser().parse(p)
    assert (run.run_id, run.commit, run.attempt) == ("plain", "unknown", 1)
    assert run.started_at is not None


def test_test_ids_statuses_and_messages(report):
    _, infos, results = JUnitParser().parse(report)
    by_id = {r.test_id: r for r in results}
    assert by_id["tests.test_a::test_ok"].status is TestStatus.PASSED
    assert by_id["tests.test_a::test_bad"].status is TestStatus.FAILED
    assert by_id["tests.test_a::test_bad"].message == "boom"
    assert by_id["tests.test_a::test_skip"].status is TestStatus.SKIPPED
    assert by_id["pytest::test_no_class"].status is TestStatus.FAILED  # suite name stands in for classname
    names = {i.test_id: (i.suite, i.name) for i in infos}
    assert names["tests.test_a::test_ok"] == ("tests.test_a", "test_ok")


def test_repeated_test_counts_attempts(report):
    _, infos, results = JUnitParser().parse(report)
    retries = [r for r in results if r.test_id == "tests.test_a::test_retry"]
    assert [(r.attempt, r.status) for r in retries] == [(1, TestStatus.FAILED), (2, TestStatus.PASSED)]
    assert sum(1 for i in infos if i.test_id == "tests.test_a::test_retry") == 1


def test_malformed_xml_raises(tmp_path):
    p = tmp_path / "bad.xml"
    p.write_text("<testsuite><testcase")
    with pytest.raises(ParseError):
        JUnitParser().parse(p)


def test_registry_finds_junit_parser(report):
    assert isinstance(get_parser(report), JUnitParser)


def test_parse_paths_reads_folders_and_skips_unknown_files(tmp_path, report):
    (tmp_path / "notes.txt").write_text("hi")
    (tmp_path / "other.xml").write_text("<html/>")
    runs, infos, results = parse_paths([tmp_path])
    assert list(runs) == ["42#2"]
    assert len(results) == 6
    assert "tests.test_a::test_ok" in infos
