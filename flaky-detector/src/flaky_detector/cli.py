"""Command line entry point. It only loads files, calls the detector and prints."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from flaky_detector.config import ConfigError, load_config
from flaky_detector.detector import detect
from flaky_detector.metadata import load_metadata
from flaky_detector.models import FlakyFinding
from flaky_detector.parsers import ParseError, parse_paths


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="flaky-detector", description="Find flaky tests in JUnit XML results.")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="analyze result files or folders (offline mode)")
    a.add_argument("paths", nargs="+", type=Path, help="JUnit XML files or folders containing them")
    a.add_argument("--config", type=Path, help="flaky.yaml (default: built-in settings)")
    a.add_argument("--metadata", type=Path, help="test_metadata.yaml")
    a.add_argument("--format", choices=["table", "json"], default="table")
    a.add_argument(
        "--max-flaky",
        type=int,
        metavar="N",
        help="exit with code 1 if more than N tests are flaky (use as a CI gate)",
    )
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    missing = [p for p in args.paths if not p.exists()]
    if missing:
        print(f"error: path not found: {', '.join(str(p) for p in missing)}", file=sys.stderr)
        return 2
    try:
        config = load_config(args.config)
        metadata = load_metadata(args.metadata)
        runs, infos, results = parse_paths(args.paths)
    except (ConfigError, ParseError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if not results:
        print("error: no test results found in the given paths", file=sys.stderr)
        return 2

    findings = detect(results, runs, infos, metadata, config)

    print(format_json(findings) if args.format == "json" else format_table(findings))
    flaky = sum(1 for f in findings if f.is_flaky)
    if args.max_flaky is not None and flaky > args.max_flaky:
        print(f"{flaky} flaky tests, more than the allowed {args.max_flaky}", file=sys.stderr)
        return 1
    return 0


def format_table(findings: Sequence[FlakyFinding]) -> str:
    if not findings:
        return "No tests found."
    rows = [("TEST", "STATUS", "MATCHED RULES")]
    for f in findings:
        rows.append((f.test_id, f.status.value, ", ".join(r.rule_name for r in f.matched_rules) or "-"))
    widths = [max(len(r[i]) for r in rows) for i in range(3)]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(r)).rstrip() for r in rows]
    for f in findings:
        for r in f.matched_rules:
            lines.append(f"  {f.test_id}: {r.evidence}")
    flaky = sum(1 for f in findings if f.is_flaky)
    lines.append(f"\n{flaky} flaky of {len(findings)} tests")
    return "\n".join(lines)


def format_json(findings: Sequence[FlakyFinding]) -> str:
    def convert(o: object) -> object:
        return o.value if hasattr(o, "value") else str(o)

    return json.dumps([asdict(f) for f in findings], default=convert, indent=2)
