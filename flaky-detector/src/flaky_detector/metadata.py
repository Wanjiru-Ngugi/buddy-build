"""Test metadata kept in its own file, apart from the results.

Example test_metadata.yaml:

    tests:
      "tests.test_payments::test_refund":
        ignore: true
        owner: payments-team
        date_added: 2026-11-30
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from flaky_detector.config import ConfigError
from flaky_detector.models import TestMetadata


def load_metadata(path: Path | None) -> dict[str, TestMetadata]:
    """Read the metadata file into a dict keyed by test id. No path means no metadata."""
    if path is None:
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e}") from e
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} is not valid YAML: {e}") from e

    if data is None:
        return {}
    tests = data.get("tests") if isinstance(data, dict) else None
    if tests is None:
        return {}
    if not isinstance(tests, dict):
        raise ConfigError(f"{path}: 'tests' must be a mapping from test id to settings")

    out: dict[str, TestMetadata] = {}
    for test_id, entry in tests.items():
        entry = entry or {}
        if not isinstance(entry, dict):
            raise ConfigError(f"{path}: entry for {test_id!r} must be a mapping")
        unknown = set(entry) - {"ignore", "owner", "date_added"}
        if unknown:
            raise ConfigError(f"{path}: {test_id!r} has unknown field(s): {', '.join(sorted(unknown))}")
        ignore = entry.get("ignore", False)
        if not isinstance(ignore, bool):
            raise ConfigError(f"{path}: {test_id!r}: ignore must be true or false")
        out[str(test_id)] = TestMetadata(
            test_id=str(test_id),
            ignore=ignore,
            owner=str(entry.get("owner", "")),
            date_added=_to_date(entry.get("date_added"), path, test_id),
        )
    return out


def _to_date(value: object, path: Path, test_id: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):  # YAML turns 2026-11-30 into a date
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as e:
        raise ConfigError(f"{path}: {test_id!r}: date_added must look like 2026-11-30") from e
