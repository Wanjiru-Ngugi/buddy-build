from helpers import F, P, S, make_result, make_run, runs_by_key

from flaky_detector.config import FlakyConfig
from flaky_detector.rules import (
    FailureRateRule,
    RetryPassRule,
    SameCommitMismatchRule,
    default_rules,
)

CFG = FlakyConfig(min_runs=4, window=10)


def history(statuses):
    runs = [make_run(f"r{i}", commit=f"c{i}", hours=i) for i, _ in enumerate(statuses)]
    return [make_result(r, s) for r, s in zip(runs, statuses)], runs_by_key(*runs)


def test_failure_rate_matches_inside_range():
    h, runs = history([P, P, F, P])  # 25%
    assert FailureRateRule().evaluate(h, runs, CFG).matched


def test_failure_rate_ignores_always_failing_and_never_failing():
    h, runs = history([F, F, F, F])
    assert not FailureRateRule().evaluate(h, runs, CFG).matched
    h, runs = history([P, P, P, P])
    assert not FailureRateRule().evaluate(h, runs, CFG).matched


def test_failure_rate_ignores_skipped_results():
    h, runs = history([P, S, S, S])
    result = FailureRateRule().evaluate(h, runs, CFG)
    assert not result.matched


def test_failure_rate_evidence_says_why():
    h, runs = history([P, P, F, P])
    assert "1 of 4" in FailureRateRule().evaluate(h, runs, CFG).evidence


def test_same_commit_mismatch_needs_both_outcomes_on_one_commit():
    a = make_run("r1", commit="same", hours=0)
    b = make_run("r2", commit="same", hours=1)
    rule = SameCommitMismatchRule()
    assert rule.evaluate([make_result(a, P), make_result(b, F)], runs_by_key(a, b), CFG).matched

    c = make_run("r3", commit="other", hours=2)
    assert not rule.evaluate([make_result(a, P), make_result(c, F)], runs_by_key(a, c), CFG).matched


def test_same_commit_mismatch_counts_in_run_retries():
    a = make_run("r1", commit="x")
    h = [make_result(a, F, attempt=1), make_result(a, P, attempt=2)]
    assert SameCommitMismatchRule().evaluate(h, runs_by_key(a), CFG).matched


def test_retry_pass_in_run_retry():
    a = make_run("r1")
    h = [make_result(a, F, attempt=1), make_result(a, P, attempt=2)]
    assert RetryPassRule().evaluate(h, runs_by_key(a), CFG).matched


def test_retry_pass_ci_rerun():
    first = make_run("r1", attempt=1)
    second = make_run("r1", attempt=2, hours=1)
    h = [make_result(first, F), make_result(second, P)]
    assert RetryPassRule().evaluate(h, runs_by_key(first, second), CFG).matched


def test_retry_pass_ignores_pass_then_fail_and_different_runs():
    a = make_run("r1")
    assert not RetryPassRule().evaluate(
        [make_result(a, P, attempt=1), make_result(a, F, attempt=2)], runs_by_key(a), CFG
    ).matched
    b = make_run("r2", hours=1)
    assert not RetryPassRule().evaluate(
        [make_result(a, F), make_result(b, P)], runs_by_key(a, b), CFG
    ).matched


def test_each_rule_has_its_own_minimum():
    assert FailureRateRule().min_runs(CFG) == 4
    assert SameCommitMismatchRule().min_runs(CFG) == 2
    assert RetryPassRule().min_runs(CFG) == 2


def test_default_rules_follow_the_config():
    def names(cfg):
        return [r.name for r in default_rules(cfg)]

    assert names(FlakyConfig()) == ["failure_rate", "same_commit_mismatch", "retry_pass"]
    assert names(FlakyConfig(same_commit_mismatch=False, retry_pass=False)) == ["failure_rate"]
