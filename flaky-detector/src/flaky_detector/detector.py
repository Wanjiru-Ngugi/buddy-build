"""Decides which tests are flaky.

The flow:

1. group_by_test      results -> one history list per test
2. select_window      keep only each test's most recent `window` runs
3. check_eligibility  ignored test, or not enough runs for any rule: skip it
4. evaluate_rules     run every rule with enough runs; FLAKY if any matched (an OR)
5. detect             build one FlakyFinding per test and rank them
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime

from flaky_detector.config import FlakyConfig
from flaky_detector.models import (
    FindingStatus,
    FlakyFinding,
    RuleResult,
    Run,
    TestInfo,
    TestMetadata,
    TestResult,
    TestStatus,
)
from flaky_detector.rules import Rule, default_rules

_EPOCH = datetime.min.replace(tzinfo=UTC)


def group_by_test(results: Iterable[TestResult]) -> dict[str, list[TestResult]]:
    """Group results by test id, keeping the input order inside each group."""
    grouped_tests: dict[str, list[TestResult]] = {}
    for result in results:
        grouped_tests.setdefault(result.test_id, []).append(result)

    return grouped_tests


def select_window(
    history: Sequence[TestResult],
    runs: Mapping[str, Run],
    window: int,
) -> list[TestResult]:
    """Keep the results that belong to the test's most recent `window` runs.

    Runs are ordered by start time, oldest first, with Run.key breaking ties; a
    run without a start time counts as the oldest. Every result of a kept run
    stays, including in-run retries. The input order is preserved.
    """

    def age(run_key: str) -> tuple[bool, datetime, str]:
        started = runs[run_key].started_at
        return (started is not None, started or _EPOCH, run_key)

    run_keys = sorted({r.run_key for r in history}, key=age)
    kept = set(run_keys[-window:])
    return [r for r in history if r.run_key in kept]


def count_runs(history: Sequence[TestResult]) -> int:
    """How many times the test ran: results that are not SKIPPED.

    An in-run retry counts as another run, so a test that failed once and passed
    on retry has 2 runs.
    """
    return sum(1 for r in history if r.status is not TestStatus.SKIPPED)


def applicable_rules(
    history: Sequence[TestResult],
    config: FlakyConfig,
    rules: Sequence[Rule],
) -> list[Rule]:
    """The rules whose own minimum (Rule.min_runs) is met by this history."""
    runs = count_runs(history)
    return [rule for rule in rules if runs >= rule.min_runs(config)]


def check_eligibility(
    history: Sequence[TestResult],
    metadata: TestMetadata | None,
    config: FlakyConfig,
    rules: Sequence[Rule],
) -> FindingStatus | None:
    """Return the skip status for a test that cannot be judged, or None if it can.

    An ignored test is skipped first, so nothing else runs for it. After that, a
    test is skipped when no rule has enough runs.
    """
    if metadata is not None and metadata.ignore:
        return FindingStatus.SKIPPED_IGNORED
    if not applicable_rules(history, config, rules):
        return FindingStatus.SKIPPED_TOO_FEW_RUNS
    return None


def evaluate_rules(
    history: Sequence[TestResult],
    runs: Mapping[str, Run],
    config: FlakyConfig,
    rules: Sequence[Rule],
) -> list[RuleResult]:
    """Run every applicable rule on one test and return all their results."""
    return [rule.evaluate(history, runs, config) for rule in applicable_rules(history, config, rules)]


def detect(
    results: Iterable[TestResult],
    runs: Mapping[str, Run],
    infos: Mapping[str, TestInfo],
    metadata: Mapping[str, TestMetadata],
    config: FlakyConfig,
    rules: Sequence[Rule] | None = None,
) -> list[FlakyFinding]:
    """Run the whole flow and return one finding per test.

    `rules` defaults to rules.default_rules(config). The list is ranked: FLAKY
    first (more matched rules first), then STABLE, then skipped tests; ties are
    broken by test id so the output is stable.
    """
    if rules is None:
        rules = default_rules(config)

    findings: list[FlakyFinding] = []
    for test_id, full_history in group_by_test(results).items():
        history = select_window(full_history, runs, config.window)
        rule_results: list[RuleResult] = []
        status = check_eligibility(history, metadata.get(test_id), config, rules)
        if status is None:
            rule_results = evaluate_rules(history, runs, config, rules)
            flaky = any(r.matched for r in rule_results)
            status = FindingStatus.FLAKY if flaky else FindingStatus.STABLE
        info = infos.get(test_id)
        findings.append(
            FlakyFinding(
                test_id=test_id,
                name=info.name if info else test_id,
                status=status,
                rule_results=tuple(rule_results),
                config=config,
            )
        )

    findings.sort(key=_rank)
    return findings


_STATUS_ORDER = {
    FindingStatus.FLAKY: 0,
    FindingStatus.STABLE: 1,
    FindingStatus.SKIPPED_IGNORED: 2,
    FindingStatus.SKIPPED_TOO_FEW_RUNS: 2,
}


def _rank(finding: FlakyFinding) -> tuple[int, int, str]:
    return (_STATUS_ORDER[finding.status], -len(finding.matched_rules), finding.test_id)
