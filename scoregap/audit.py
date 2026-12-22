"""Check exported results against an independently declared roster."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from .inputs import load_roster, records

OUTCOMES = ("pass", "fail", "unknown", "error", "excluded")
CLAIM_FIELDS = ("export_rows", "export_passed", "roster_passed")


def load_export(path: Path) -> dict[str, dict[str, list[str]]]:
    runs = defaultdict(lambda: defaultdict(list))
    for line, (run, task, outcome) in records(path, ("run", "task_id", "outcome")):
        if outcome not in OUTCOMES:
            raise ValueError(f"{path}:{line}: expected one of {', '.join(OUTCOMES)}")
        runs[run][task].append(outcome)
    if not runs:
        raise ValueError(f"{path}: no runs found")
    return runs


def load_claims(path: Path) -> dict[str, dict[str, int]]:
    claims = {}
    for line, (run, *values) in records(path, ("run", *CLAIM_FIELDS)):
        if run in claims:
            raise ValueError(f"{path}:{line}: duplicate claim for {run!r}")
        if any(not value.isascii() or not value.isdecimal() for value in values):
            raise ValueError(f"{path}:{line}: claims must be nonnegative integers")
        claims[run] = dict(zip(CLAIM_FIELDS, map(int, values)))
    return claims


def audit_run(roster: set[str], export: dict[str, list[str]], claim: dict[str, int] | None) -> dict:
    joined = roster.intersection(export)
    duplicates = sorted(task for task, values in export.items() if len(values) > 1)
    extra = sorted(export.keys() - roster)
    missing = sorted(roster - export.keys())
    accepted = {task: export[task][0] for task in joined if len(export[task]) == 1}
    counts = Counter(accepted.values())
    actual = {
        "export_rows": sum(map(len, export.values())),
        "export_passed": sum(values.count("pass") for values in export.values()),
        "roster_passed": counts["pass"],
    }
    scored = counts["pass"] + counts["fail"]
    checks = {
        key: {"claimed": claim[key], "actual": actual[key], "matches": claim[key] == actual[key]}
        for key in CLAIM_FIELDS
    } if claim is not None else {}
    return {
        **actual,
        "matched_ids": len(joined),
        "scored_ids": scored,
        "missing_ids": missing,
        "out_of_roster_ids": extra,
        "duplicate_ids": duplicates,
        "error_ids": sorted(task for task, status in accepted.items() if status == "error"),
        "excluded_ids": sorted(task for task, status in accepted.items() if status == "excluded"),
        "explicit_unknown_ids": sorted(task for task, status in accepted.items() if status == "unknown"),
        "roster_failed": counts["fail"],
        "unscored_roster_count": len(roster) - scored,
        "fixed_roster_bounds": {
            "low_passes": counts["pass"],
            "high_passes": len(roster) - counts["fail"],
            "denominator": len(roster),
        },
        "count_checks": checks,
    }


def audit(roster: set[str], runs: dict, claims: dict, *, require_complete: bool = False) -> dict:
    results = {name: audit_run(roster, export, claims.get(name)) for name, export in sorted(runs.items())}
    extra_claims = sorted(claims.keys() - runs.keys())
    failed = []
    for name, run in results.items():
        reasons = []
        if run["out_of_roster_ids"]:
            reasons.append("out_of_roster_ids")
        if run["duplicate_ids"]:
            reasons.append("duplicate_ids")
        if any(not check["matches"] for check in run["count_checks"].values()):
            reasons.append("count_mismatch")
        if require_complete and run["unscored_roster_count"]:
            reasons.append("incomplete_roster")
        if reasons:
            failed.append({"run": name, "reasons": reasons})
    return {
        "schema_version": 1,
        "ok": not (failed or extra_claims),
        "roster_size": len(roster),
        "require_complete": require_complete,
        "failed_runs": failed,
        "claims_without_export": extra_claims,
        "runs": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit a benchmark export. Write reproducible JSON to stdout.")
    parser.add_argument("roster", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--claims", type=Path, help="optional CSV with explicit integer aggregate claims")
    parser.add_argument("--require-complete", action="store_true", help="also fail if any roster task is unscored")
    args = parser.parse_args(argv)
    try:
        sources = {"roster": args.roster, "results": args.results}
        if args.claims:
            sources["claims"] = args.claims
        fingerprints = {name: sha256(path.read_bytes()).hexdigest() for name, path in sources.items()}
        roster = load_roster(args.roster)
        runs = load_export(args.results)
        claims = load_claims(args.claims) if args.claims else {}
        report = audit(roster, runs, claims, require_complete=args.require_complete)
        if any(sha256(path.read_bytes()).hexdigest() != fingerprints[name] for name, path in sources.items()):
            raise ValueError("an input changed during the audit; use a frozen copy")
    except (OSError, ValueError, csv.Error) as error:
        print(f"scoregap audit: {error}", file=sys.stderr)
        return 2
    report["sha256"] = fingerprints
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
