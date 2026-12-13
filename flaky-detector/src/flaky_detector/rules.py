"""Flakiness rules. Each rule looks at one test's history and says yes or no."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Mapping, Sequence

from flaky_detector.config import FlakyConfig
from flaky_detector.models import RuleResult, Run, TestResult, TestStatus


class Rule(ABC):
    """Base class for a flakiness rule.

    To add a rule: subclass Rule, set `name`, implement `min_runs` and
    `evaluate`, and add it to `default_rules`.
    """

    name: str

    @abstractmethod
    def min_runs(self, config: FlakyConfig) -> int:
        """How many executions of a test this rule needs before it can judge it."""

    @abstractmethod
    def evaluate(
        self,
        history: Sequence[TestResult],
        runs: Mapping[str, Run],
        config: FlakyConfig,
    ) -> RuleResult:
        """Judge one test. `history` holds that test's results inside the window
        and `runs` maps Run.key to Run. Skipped results can be present: ignore them."""


class FailureRateRule(Rule):
    """Flaky if the failure rate falls inside config.fail_rate_range."""

    name = "failure_rate"

    def min_runs(self, config: FlakyConfig) -> int:
        return config.min_runs

    def evaluate(
        self,
        history: Sequence[TestResult],
        runs: Mapping[str, Run],
        config: FlakyConfig,
    ) -> RuleResult:
        executed = [r for r in history if r.status is not TestStatus.SKIPPED]
        if not executed:
            return RuleResult(self.name, False, "no executed runs")
        failed = sum(1 for r in executed if r.status is TestStatus.FAILED)
        rate = failed / len(executed)
        low, high = config.fail_rate_range
        matched = low <= rate <= high
        return RuleResult(
            self.name,
            matched,
            f"failed {failed} of {len(executed)} runs ({rate:.0%}); flaky range is {low:.0%} to {high:.0%}",
        )


class SameCommitMismatchRule(Rule):
    """Flaky if the test both passed and failed on the same commit."""

    name = "same_commit_mismatch"

    def min_runs(self, config: FlakyConfig) -> int:
        return 2

    def evaluate(
        self,
        history: Sequence[TestResult],
        runs: Mapping[str, Run],
        config: FlakyConfig,
    ) -> RuleResult:
        by_commit: dict[str, list[TestStatus]] = defaultdict(list)
        for r in history:
            if r.status is TestStatus.SKIPPED or r.run_key not in runs:
                continue
            by_commit[runs[r.run_key].commit].append(r.status)
        for commit, statuses in sorted(by_commit.items()):
            if TestStatus.PASSED in statuses and TestStatus.FAILED in statuses:
                passed = statuses.count(TestStatus.PASSED)
                failed = statuses.count(TestStatus.FAILED)
                return RuleResult(
                    self.name, True, f"commit {commit[:8]}: passed {passed}x and failed {failed}x"
                )
        return RuleResult(self.name, False, "no commit with both a pass and a failure")


class RetryPassRule(Rule):
    """Flaky if the test failed and then passed when the same run was retried.

    A retry is either another attempt inside one run (the test executed twice in
    one file) or a CI re-run (same run_id, higher attempt).
    """

    name = "retry_pass"

    def min_runs(self, config: FlakyConfig) -> int:
        return 2

    def evaluate(
        self,
        history: Sequence[TestResult],
        runs: Mapping[str, Run],
        config: FlakyConfig,
    ) -> RuleResult:
        by_run_id: dict[str, list[tuple[int, int, TestStatus]]] = defaultdict(list)
        for r in history:
            if r.status is TestStatus.SKIPPED or r.run_key not in runs:
                continue
            run = runs[r.run_key]
            by_run_id[run.run_id].append((run.attempt, r.attempt, r.status))
        for run_id, items in sorted(by_run_id.items()):
            items.sort(key=lambda x: (x[0], x[1]))
            seen_failure = False
            for _, _, status in items:
                if status is TestStatus.FAILED:
                    seen_failure = True
                elif status is TestStatus.PASSED and seen_failure:
                    return RuleResult(self.name, True, f"run {run_id}: failed, then passed on a retry")
        return RuleResult(self.name, False, "no run where a failure was followed by a pass")


def default_rules(config: FlakyConfig) -> list[Rule]:
    """The rules switched on by the config."""
    rules: list[Rule] = [FailureRateRule()]
    if config.same_commit_mismatch:
        rules.append(SameCommitMismatchRule())
    if config.retry_pass:
        rules.append(RetryPassRule())
    return rules
