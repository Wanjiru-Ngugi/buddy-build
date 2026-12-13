import json
from pathlib import Path

from flaky_detector.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
ARGS = [
    "analyze", str(EXAMPLES / "runs"),
    "--config", str(EXAMPLES / "flaky.yaml"),
    "--metadata", str(EXAMPLES / "test_metadata.yaml"),
]


def test_bad_config_exits_with_2(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("min_runs: 0\n")
    assert main(["analyze", str(EXAMPLES / "runs"), "--config", str(bad)]) == 2
    assert "min_runs" in capsys.readouterr().err


def test_no_results_exits_with_2(tmp_path, capsys):
    assert main(["analyze", str(tmp_path)]) == 2


def test_example_runs_end_to_end(capsys):
    assert main(ARGS + ["--format", "json"]) == 0
    findings = {f["test_id"]: f for f in json.loads(capsys.readouterr().out)}
    status = {k: v["status"] for k, v in findings.items()}
    assert status == {
        "tests.test_math::test_add": "stable",
        "tests.test_math::test_broken": "stable",
        "tests.test_net::test_fetch": "flaky",
        "tests.test_net::test_timeout": "flaky",
        "tests.test_cache::test_warm_start": "flaky",
        "tests.test_payments::test_refund": "skipped_ignored",
        "tests.test_new::test_just_added": "skipped_too_few_runs",
    }
    def matched(test_id):
        return {r["rule_name"] for r in findings[test_id]["rule_results"] if r["matched"]}

    assert matched("tests.test_net::test_timeout") == {"failure_rate"}
    assert "same_commit_mismatch" in matched("tests.test_net::test_fetch")
    assert "retry_pass" in matched("tests.test_cache::test_warm_start")


def test_max_flaky_gate(capsys):
    assert main(ARGS + ["--max-flaky", "0"]) == 1
    assert main(ARGS + ["--max-flaky", "10"]) == 0


def test_missing_path_exits_with_2(tmp_path, capsys):
    assert main(["analyze", str(tmp_path / "nope")]) == 2
    assert "path not found" in capsys.readouterr().err
