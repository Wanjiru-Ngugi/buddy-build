# flaky-detector

A Python tool that reads JUnit XML test results and reports which tests are flaky.

## Set up and run

Create a virtual environment once, at the repo root, and install the package into it.

Windows (cmd), from the repo root:

```
python -m venv .venv
.venv\Scripts\python -m pip install -e "flaky-detector[dev]"
```

macOS or Linux, from the repo root:

```
python3 -m venv .venv
.venv/bin/python -m pip install -e "flaky-detector[dev]"
```

Then, from the `flaky-detector` folder, run the tool with the helper script. It
finds the virtual environment for you, so there is nothing to activate:

```
flaky analyze examples\runs --config examples\flaky.yaml --metadata examples\test_metadata.yaml
flaky analyze examples\runs --format json --max-flaky 0
```

On macOS or Linux, use `sh flaky.sh` instead of `flaky` (`flaky.cmd` is the Windows
version), and `/` in paths.

Run the tests with the virtual environment's Python: `..\.venv\Scripts\python -m pytest`
on Windows, `../.venv/bin/python -m pytest` on macOS or Linux.

The scripts call `python -m flaky_detector` rather than the `flaky-detector`
command that pip installs. That command is a small `.exe` launcher, and some
Windows security settings block those.

`--max-flaky N` makes the tool exit with code 1 when more than N tests are flaky,
so it can be used as a CI gate.

`analyze` is offline mode: it reads JUnit files from the paths you give. Reading
history from the Go service (`results-service`) is not built yet.

## Layout

```
src/flaky_detector/
  models.py     data types: Run, TestResult, TestInfo, TestMetadata, RuleResult, FlakyFinding
  config.py     FlakyConfig (frozen dataclass) and YAML loading
  metadata.py   loads test_metadata.yaml (ignore, owner, date_added)
  parsers/      ResultParser protocol, registry, junit.py
  rules.py      Rule base class, the three rules, default_rules
  detector.py   grouping, window, eligibility and the detect() flow
  cli.py        loads files, calls detect(), prints the report
examples/       sample runs and config
```

## How a test is judged

1. Results are grouped by test id and cut to each test's most recent `window` runs.
2. A test marked `ignore` in the metadata file is skipped.
3. Each rule has its own minimum number of runs. The failure-rate rule uses
   `min_runs` from the config, the other two need 2. A test with too few runs for
   every rule is skipped.
4. The remaining rules run, and the test is flaky if any rule matched.

The rules are failure rate, same-commit mismatch (passed and failed on one commit)
and retry pass (failed, then passed on a retry).

## Run details in JUnit files

JUnit has no place for CI details such as the commit. The parser reads them from
`<property>` elements in the first `<testsuite>`: `run_id`, `commit`, `branch`,
`attempt`, `build_id`, `session_id`, `started_at`. See `examples/runs/run-001.xml`.
Missing values fall back to defaults: the file name as run id, `unknown` as commit,
and the file's modified time.

## Test ids

A test id is `suite::name`, for example `tests.test_net::test_fetch`. The suite is
the JUnit `classname`, or the `<testsuite>` name when there is none.
