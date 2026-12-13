"""Plain data types shared by parsers, rules and the detector."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from flaky_detector.config import FlakyConfig


class TestStatus(StrEnum):
    __test__ = False  # tell pytest this is not a test class

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class Run:
    """One CI run. A re-run of the same workflow keeps run_id and increments attempt."""

    run_id: str
    commit: str
    branch: str = ""
    attempt: int = 1
    build_id: str = ""
    session_id: str = ""
    started_at: datetime | None = None

    @property
    def key(self) -> str:
        """Unique key of this run attempt. TestResult.run_key points at it."""
        return f"{self.run_id}#{self.attempt}"


@dataclass(frozen=True)
class TestInfo:
    """Who a test is. test_id is the stable key "suite::name"."""

    __test__ = False

    test_id: str
    name: str
    suite: str = ""


@dataclass(frozen=True)
class TestResult:
    """The outcome of one execution of one test.

    attempt counts executions of the same test inside one run (1 = first try,
    2 = the retry, and so on).
    """

    __test__ = False

    test_id: str
    run_key: str
    status: TestStatus
    attempt: int = 1
    duration: float = 0.0
    message: str = ""


@dataclass(frozen=True)
class TestMetadata:
    """Facts about a test that are not in the results. Loaded from test_metadata.yaml."""

    __test__ = False

    test_id: str
    ignore: bool = False
    owner: str = ""
    date_added: date | None = None


@dataclass(frozen=True)
class RuleResult:
    """What one rule concluded about one test."""

    rule_name: str
    matched: bool
    evidence: str = ""


class FindingStatus(StrEnum):
    FLAKY = "flaky"
    STABLE = "stable"
    SKIPPED_IGNORED = "skipped_ignored"
    SKIPPED_TOO_FEW_RUNS = "skipped_too_few_runs"


@dataclass(frozen=True)
class FlakyFinding:
    """The verdict for one test, with the evidence and the config that produced it."""

    test_id: str
    name: str
    status: FindingStatus
    rule_results: tuple[RuleResult, ...]
    config: FlakyConfig

    @property
    def is_flaky(self) -> bool:
        return self.status is FindingStatus.FLAKY

    @property
    def matched_rules(self) -> tuple[RuleResult, ...]:
        return tuple(r for r in self.rule_results if r.matched)
