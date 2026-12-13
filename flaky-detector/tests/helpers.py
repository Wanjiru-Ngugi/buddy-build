"""Small builders so tests read like the situation they describe."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from flaky_detector.models import Run, TestResult, TestStatus

P, F, S = TestStatus.PASSED, TestStatus.FAILED, TestStatus.SKIPPED
T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def make_run(run_id: str, commit: str = "c1", attempt: int = 1, hours: int = 0) -> Run:
    return Run(run_id=run_id, commit=commit, branch="main", attempt=attempt,
               started_at=T0 + timedelta(hours=hours))


def make_result(run: Run, status: TestStatus, test_id: str = "s::t", attempt: int = 1) -> TestResult:
    return TestResult(test_id=test_id, run_key=run.key, status=status, attempt=attempt)


def runs_by_key(*runs: Run) -> dict[str, Run]:
    return {r.key: r for r in runs}
