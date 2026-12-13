"""Tests for the detection flow in detector.py."""

from helpers import F, P, S, make_result, make_run, runs_by_key

from flaky_detector import detector
from flaky_detector.config import FlakyConfig
from flaky_detector.models import FindingStatus, TestInfo, TestMetadata
from flaky_detector.rules import default_rules

CFG = FlakyConfig(min_runs=4, window=10)


def series(test_id, statuses, commit_prefix="c", start=0):
    """One result per run, each run on its own commit."""
    runs = [
        make_run(f"{test_id}-r{i}", commit=f"{commit_prefix}{i}", hours=start + i)
        for i in range(len(statuses))
    ]
    return runs, [make_result(r, s, test_id=test_id) for r, s in zip(runs, statuses)]


# --- helpers -----------------------------------------------------------------

def test_group_by_test_keeps_order_inside_groups():
    r = make_run("r1")
    a1, b1, a2 = make_result(r, P, "a"), make_result(r, P, "b"), make_result(r, F, "a", attempt=2)
    groups = detector.group_by_test([a1, b1, a2])
    assert groups == {"a": [a1, a2], "b": [b1]}


def test_select_window_keeps_the_most_recent_runs():
    runs, results = series("t", [P, P, F, P, P])
    kept = detector.select_window(results, runs_by_key(*runs), window=3)
    assert [r.run_key for r in kept] == [runs[2].key, runs[3].key, runs[4].key]


def test_select_window_keeps_every_result_of_a_kept_run():
    runs, results = series("t", [P, P, P])
    retry = make_result(runs[2], P, "t", attempt=2)
    kept = detector.select_window(results + [retry], runs_by_key(*runs), window=1)
    assert kept == [results[2], retry]


def test_select_window_larger_than_history_keeps_everything():
    runs, results = series("t", [P, F])
    assert detector.select_window(results, runs_by_key(*runs), window=30) == results


def test_count_runs_does_not_count_skipped():
    runs, results = series("t", [P, S, F, S])
    assert detector.count_runs(results) == 2


def test_count_runs_counts_in_run_retries():
    r = make_run("r1")
    assert detector.count_runs([make_result(r, F, attempt=1), make_result(r, P, attempt=2)]) == 2


def test_applicable_rules_respect_each_rules_own_minimum():
    _, two = series("t", [P, F])
    names = [r.name for r in detector.applicable_rules(two, CFG, default_rules(CFG))]
    assert names == ["same_commit_mismatch", "retry_pass"]  # failure_rate needs 4

    _, four = series("t", [P, F, P, P])
    names = [r.name for r in detector.applicable_rules(four, CFG, default_rules(CFG))]
    assert names == ["failure_rate", "same_commit_mismatch", "retry_pass"]


# --- eligibility -------------------------------------------------------------

def test_ignored_test_is_skipped_before_anything_else():
    _, h = series("t", [P, F, P, F])
    status = detector.check_eligibility(h, TestMetadata("t", ignore=True), CFG, default_rules(CFG))
    assert status is FindingStatus.SKIPPED_IGNORED


def test_too_few_runs_for_every_rule_is_skipped():
    _, h = series("t", [F])
    status = detector.check_eligibility(h, None, CFG, default_rules(CFG))
    assert status is FindingStatus.SKIPPED_TOO_FEW_RUNS


def test_eligible_test_returns_none():
    _, h = series("t", [P, F])
    assert detector.check_eligibility(h, None, CFG, default_rules(CFG)) is None


# --- the whole flow ----------------------------------------------------------

def run_detect(*groups, metadata=None, config=CFG):
    runs, results, infos = {}, [], {}
    for test_id, rs, rr in groups:
        runs.update(runs_by_key(*rs))
        results += rr
        infos[test_id] = TestInfo(test_id, test_id.split("::")[-1], "suite")
    return detector.detect(results, runs, infos, metadata or {}, config)


def by_id(findings):
    return {f.test_id: f for f in findings}


def test_flaky_if_any_rule_matches():
    # 1 failure in 5 runs: failure_rate matches. No commit or retry evidence.
    findings = by_id(run_detect(("s::rate", *series("s::rate", [P, P, F, P, P]))))
    f = findings["s::rate"]
    assert f.status is FindingStatus.FLAKY and f.is_flaky
    assert [r.rule_name for r in f.matched_rules] == ["failure_rate"]


def test_same_commit_mismatch_flags_a_test_with_few_runs():
    a, b = make_run("r1", commit="same"), make_run("r2", commit="same", hours=1)
    results = [make_result(a, P, "s::few"), make_result(b, F, "s::few")]
    f = by_id(run_detect(("s::few", [a, b], results)))["s::few"]
    assert f.is_flaky
    assert "same_commit_mismatch" in [r.rule_name for r in f.matched_rules]


def test_stable_tests_are_not_flagged():
    findings = by_id(run_detect(
        ("s::good", *series("s::good", [P, P, P, P, P])),
        ("s::broken", *series("s::broken", [F, F, F, F, F])),  # always failing is broken, not flaky
    ))
    assert findings["s::good"].status is FindingStatus.STABLE
    assert findings["s::broken"].status is FindingStatus.STABLE


def test_skipped_statuses_and_finding_details():
    meta = {"s::ign": TestMetadata("s::ign", ignore=True)}
    findings = by_id(run_detect(
        ("s::ign", *series("s::ign", [P, F, P, F, P])),
        ("s::new", *series("s::new", [P])),
        metadata=meta,
    ))
    assert findings["s::ign"].status is FindingStatus.SKIPPED_IGNORED
    assert findings["s::new"].status is FindingStatus.SKIPPED_TOO_FEW_RUNS
    assert findings["s::new"].name == "new"
    assert findings["s::new"].config == CFG


def test_results_outside_the_window_are_ignored():
    # Old failures fall out of a window of 4 runs, so the recent history is clean.
    cfg = FlakyConfig(min_runs=4, window=4)
    findings = by_id(run_detect(("s::old", *series("s::old", [F, P, F, P, P, P, P])), config=cfg))
    assert findings["s::old"].status is FindingStatus.STABLE


def test_findings_are_ranked_flaky_first():
    findings = run_detect(
        ("s::a_stable", *series("s::a_stable", [P] * 5)),
        ("s::b_flaky", *series("s::b_flaky", [P, F, P, P, P])),
        ("s::c_new", *series("s::c_new", [P])),
    )
    assert [f.test_id for f in findings] == ["s::b_flaky", "s::a_stable", "s::c_new"]
