"""Settings that decide what counts as flaky."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigError(ValueError):
    """The config file or its values are not valid."""


@dataclass(frozen=True)
class FlakyConfig:
    """Rules for deciding that a test is flaky. Loaded from YAML, see flaky.yaml.

    min_runs:             runs the failure-rate rule needs before it judges a test.
                          Other rules set their own minimum (see rules.py).
    window:               how many of a test's most recent runs to look at.
    fail_rate_range:      (low, high) failure rate, as fractions. A test is flaky
                          if its failure rate is inside this range. A test that
                          always fails (rate 1.0) is broken, not flaky.
    same_commit_mismatch: turn on the "passed and failed on one commit" rule.
    retry_pass:           turn on the "failed, then passed on a retry" rule.
    """

    min_runs: int = 10
    window: int = 30
    fail_rate_range: tuple[float, float] = (0.05, 0.95)
    same_commit_mismatch: bool = True
    retry_pass: bool = True

    def __post_init__(self) -> None:
        if self.min_runs < 1:
            raise ConfigError("min_runs must be at least 1")
        if self.window < self.min_runs:
            raise ConfigError("window must be at least min_runs")
        low, high = self.fail_rate_range
        if not (0.0 <= low <= high <= 1.0):
            raise ConfigError("fail_rate_range must be [low, high] with 0 <= low <= high <= 1")


def load_config(path: Path | None) -> FlakyConfig:
    """Read a config file. With no path, return the defaults."""
    if path is None:
        return FlakyConfig()
    raw = _read_mapping(path)

    known = set(FlakyConfig.__dataclass_fields__)
    unknown = set(raw) - known
    if unknown:
        raise ConfigError(
            f"{path}: unknown setting(s): {', '.join(sorted(unknown))}. "
            f"Known settings: {', '.join(sorted(known))}"
        )
    if "fail_rate_range" in raw:
        value = raw["fail_rate_range"]
        if not (isinstance(value, (list, tuple)) and len(value) == 2):
            raise ConfigError(f"{path}: fail_rate_range must be a list of two numbers")
        raw["fail_rate_range"] = (float(value[0]), float(value[1]))
    for key in ("same_commit_mismatch", "retry_pass"):
        if key in raw and not isinstance(raw[key], bool):
            raise ConfigError(f"{path}: {key} must be true or false")
    for key in ("min_runs", "window"):
        if key in raw and (not isinstance(raw[key], int) or isinstance(raw[key], bool)):
            raise ConfigError(f"{path}: {key} must be a whole number")
    return FlakyConfig(**raw)


def _read_mapping(path: Path) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e}") from e
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} is not valid YAML: {e}") from e
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping of settings")
    return data
