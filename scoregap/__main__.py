"""Command-line interface for Scoregap."""
import argparse
import csv
import sys
from pathlib import Path

from . import __version__
from .core import compare, summarize
from .inputs import load_results, load_roster
from .render import pct, render


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit benchmark rankings with missing outcomes.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("roster", type=Path, help="CSV with one task_id column")
    parser.add_argument("results", type=Path, help="CSV with run,task_id,outcome columns")
    parser.add_argument("--html", type=Path, help="write a new offline HTML report")
    parser.add_argument("--fail-on-reversal", action="store_true", help="exit 1 if a known-only lead can flip")
    args = parser.parse_args(argv)
    try:
        roster = load_roster(args.roster)
        runs = summarize(roster, load_results(args.results, roster))
        pairs = compare(runs)
        if args.html:
            with args.html.open("x", encoding="utf-8") as output:
                output.write(render(runs, pairs))
    except (OSError, ValueError, csv.Error) as error:
        print(f"scoregap: {error}", file=sys.stderr)
        return 2

    for run in runs:
        print(f"{run.name}: {run.observed}/{run.total} known; "
              f"known-only {pct(run.observed_rate)}; full roster {pct(run.low)}–{pct(run.high)}")
    flips = sum(p.can_reverse for p in pairs)
    print(f"{flips} of {len(pairs)} pairwise leads could flip.")
    if args.html:
        print(f"Report: {args.html}")
    return int(args.fail_on_reversal and flips > 0)


if __name__ == "__main__":
    raise SystemExit(main())
