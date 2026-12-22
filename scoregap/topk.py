"""Rank bounds and minimal exclusion witnesses for a fixed binary roster."""
import argparse
import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .inputs import load_roster, load_results, records


@dataclass(frozen=True)
class Run:
    name: str
    passed: int
    unknown: tuple[str, ...]

    @property
    def high(self) -> int:
        return self.passed + len(self.unknown)


def read_runs(roster: set[str], results: Path, planned: Path | None) -> list[Run]:
    """The run manifest includes runs with no export rows."""
    if planned is None:
        observed = load_results(results, roster)
    else:
        observed = {}
        for line, (name,) in records(planned, ("run",)):
            if name in observed:
                raise ValueError(f"{planned}:{line}: duplicate run {name!r}")
            observed[name] = {}
        if not observed:
            raise ValueError(f"{planned}: expected at least one run")
        for line, (name, task, outcome) in records(results, ("run", "task_id", "outcome")):
            if name not in observed:
                raise ValueError(f"{results}:{line}: unplanned run {name!r}")
            if task not in roster:
                raise ValueError(f"{results}:{line}: off-roster task {task!r}")
            if outcome not in {"pass", "fail", "unknown"}:
                raise ValueError(f"{results}:{line}: invalid outcome {outcome!r}")
            if task in observed[name]:
                raise ValueError(f"{results}:{line}: duplicate result for {name!r}, {task!r}")
            observed[name][task] = outcome
    return [
        Run(name, sum(v == "pass" for v in rows.values()),
            tuple(sorted(task for task in roster if rows.get(task, "unknown") == "unknown")))
        for name, rows in observed.items()
    ]


def rank_report(runs: list[Run], k: int, tie: str) -> list[dict]:
    """Priority is manifest order for fixed ties; no probability model is used.

    Rank endpoints are sharp, but not necessarily every intervening rank is attainable.
    A witness sets listed unknown slots to pass and all other unknowns to fail.
    """
    if tie not in {"shared", "conservative", "fixed"}:
        raise ValueError("invalid tie rule")
    if not 1 <= k <= len(runs):
        raise ValueError("k must be between 1 and the number of runs")
    if len({r.name for r in runs}) != len(runs):
        raise ValueError("duplicate run name")

    output = []
    for i, focal in enumerate(runs):
        best = worst = 1
        costs = []
        for j, rival in enumerate(runs):
            if j == i:
                continue
            # A rival must exceed the focal score by one if a tie does not count ahead.
            delta = int(not (tie == "conservative" or (tie == "fixed" and j < i)))
            best += rival.passed >= focal.high + delta
            worst += rival.high >= focal.passed + delta
            needed = max(0, focal.passed + delta - rival.passed)
            if needed <= len(rival.unknown):
                costs.append((needed, rival.name, rival.unknown[:needed]))

        witness = None
        if len(costs) >= k:
            selected = sorted(costs)[:k]
            witness = {
                "minimum_unknown_passes": sum(n for n, _, _ in selected),
                "rivals_ahead": [
                    {"run": name, "pass_task_ids": list(tasks)}
                    for _, name, tasks in selected
                ],
            }
        output.append({
            "run": focal.name,
            "known_passes": focal.passed,
            "unknown": len(focal.unknown),
            "best_rank": best,
            "worst_rank": worst,
            "possible_top_k": best <= k,
            "guaranteed_top_k": worst <= k,
            "exclusion_witness": witness,
        })
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--runs", type=Path, help="CSV with run column; order sets fixed tie priority")
    parser.add_argument("--k", type=int, default=1)
    parser.add_argument("--tie", choices=("shared", "conservative", "fixed"), default="shared")
    args = parser.parse_args(argv)
    try:
        if args.tie == "fixed" and args.runs is None:
            raise ValueError("fixed tie priority requires an explicit --runs manifest")
        paths = {"roster": args.roster, "results": args.results}
        if args.runs is not None:
            paths["runs"] = args.runs
        # Score exactly the bytes hashed in the receipt, even if the source changes.
        with TemporaryDirectory(prefix="scoregap-") as directory:
            frozen = {}
            fingerprints = {}
            for name, path in paths.items():
                data = path.read_bytes()
                fingerprints[name] = hashlib.sha256(data).hexdigest()
                frozen[name] = Path(directory) / f"{name}.csv"
                frozen[name].write_bytes(data)
            roster = load_roster(frozen["roster"])
            runs = read_runs(roster, frozen["results"], frozen.get("runs"))
            if args.runs is None:
                runs.sort(key=lambda r: r.name)
            report = rank_report(runs, args.k, args.tie)
        print(json.dumps({
            "schema_version": 1,
            "scope": "planned_runs" if args.runs is not None else "observed_runs_only",
            "roster_size": len(roster),
            "k": args.k,
            "tie": args.tie,
            "priority": [r.name for r in runs] if args.tie == "fixed" else None,
            "sha256": fingerprints,
            "witness_semantics": "listed unknown slots pass; all other unknown slots fail",
            "runs": report,
        }, indent=2, ensure_ascii=False))
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        print(f"scoregap.topk: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
