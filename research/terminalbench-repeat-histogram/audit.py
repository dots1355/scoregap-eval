"""Reconstruct anonymous repeat-trial histograms from rounded aggregates."""

import argparse
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations_with_replacement, product
import json
from math import ceil, comb, floor, sqrt
from pathlib import Path
import subprocess

REV = "12b7565679ce5006230b820666353673a133db93"
TASKS, BASE = 89, 5
METRICS = "leaderboard/src/leaderboard/core/metrics.py"
STATIC = "leaderboard/src/leaderboard/ci/static_analysis.py"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer_interval(center, radius, lower, upper):
    """Inclusive rounding bands conservatively allow either exact tie."""
    return range(max(lower, ceil(center - radius)), min(upper, floor(center + radius)) + 1)


def invert_moments(moments):
    """Binomial inversion: M[k] = sum_f h[f] choose(f,k)."""
    hist = [0] * len(moments)
    for f in range(len(hist) - 1, -1, -1):
        hist[f] = moments[f] - sum(hist[g] * comb(g, f) for g in range(f + 1, len(hist)))
    return hist


def extra_patterns(extra):
    if extra == 0:
        yield ()
    elif extra == 1:
        yield from (((6, f),) for f in range(7))
    elif extra == 2:
        yield from (((7, f),) for f in range(8))
        yield from (((6, f), (6, g)) for f, g in combinations_with_replacement(range(7), 2))
    else:
        raise ValueError("This audit supports at most two additional trials")


def summarize(groups, tasks, trials):
    """Groups are counts of (attempts, failures, number of tasks)."""
    require(sum(h for _, _, h in groups) == tasks, "Task count mismatch")
    require(sum(n * h for n, _, h in groups) == trials, "Trial count mismatch")
    successes = sum((n - f) * h for n, f, h in groups)
    macro = sum((F(n - f, n) * h for n, f, h in groups), F(0)) / tasks
    passk = [
        1 - sum((F(comb(f, k), comb(n, k)) * h for n, f, h in groups), F(0)) / tasks
        for k in range(2, 6)
    ]
    # Independent Bernoulli repeats within tasks, independent across tasks,
    # and fixed trial counts; separate the two estimands.
    var_macro = sum((F((n - f) * f, n * n * (n - 1)) * h for n, f, h in groups), F(0)) / tasks**2
    var_micro = sum((F((n - f) * f, n - 1) * h for n, f, h in groups), F(0)) / trials**2
    return {
        "successes": successes,
        "micro": F(successes, trials),
        "macro": macro,
        "passk": passk,
        "var_macro": var_macro,
        "var_micro": var_micro,
        "always_success": sum(h for _, f, h in groups if f == 0),
        "always_failure": sum(h for n, f, h in groups if f == n),
        "mixed": sum(h for n, f, h in groups if 0 < f < n),
    }


def recover(metrics, tasks=TASKS):
    trials = metrics["n_trials"]
    require(type(tasks) is int and tasks > 0, "Invalid task count")
    require(
        type(trials) is int and tasks * BASE <= trials <= tasks * BASE + 2, "Unsupported roster"
    )
    acc = F(metrics["accuracy"])
    se = F(metrics["accuracy_stderr"])
    require(0 <= acc <= 100 and 0 <= se <= 100, "Invalid percentage")
    passk = [F(metrics[f"pass_at_{k}"]) for k in range(2, 6)]
    require(all(0 <= p <= 1 for p in passk), "Invalid pass@k")
    out = []
    for extra in extra_patterns(trials - tasks * BASE):
        count5 = tasks - len(extra)
        if count5 < 0:
            continue
        for success in integer_interval(trials * acc / 100, F(trials, 20000), 0, trials):
            fail5 = trials - success - sum(f for _, f in extra)
            if not 0 <= fail5 <= BASE * count5:
                continue
            moments = [[count5], [fail5]]
            for k, reported in enumerate(passk, 2):
                den = comb(BASE, k)
                correction = sum((F(comb(f, k), comb(n, k)) for n, f in extra), F(0))
                moments.append(
                    integer_interval(
                        den * (tasks * (1 - reported) - correction),
                        F(den * tasks, 20000),
                        0,
                        den * count5,
                    )
                )
            for vector in product(*moments):
                hist = invert_moments(vector)
                if min(hist) < 0:
                    continue
                groups = [(BASE, f, h) for f, h in enumerate(hist) if h]
                groups += [(n, f, h) for (n, f), h in sorted(Counter(extra).items())]
                stats = summarize(groups, tasks, trials)
                variance = stats["var_macro"] * 10000
                se_ok = max(F(0), se - F(1, 200)) ** 2 <= variance <= (se + F(1, 200)) ** 2
                out.append((tuple(sorted(groups)), stats, se_ok))
    require(len({tuple(g) for g, _, _ in out}) == len(out), "Duplicate candidates")
    return out


def serial_candidate(groups, stats, se_ok):
    return {
        "histogram": [{"attempts": n, "failures": f, "tasks": h} for n, f, h in groups],
        "matches_stderr": se_ok,
        "successes": stats["successes"],
        "all_success_tasks": stats["always_success"],
        "all_failure_tasks": stats["always_failure"],
        "mixed_tasks": stats["mixed"],
        "trial_weighted_accuracy": str(stats["micro"]),
        "equal_task_accuracy": str(stats["macro"]),
        "pass_at_2_to_5": [str(x) for x in stats["passk"]],
        "equal_task_variance": str(stats["var_macro"]),
        "trial_weighted_variance": str(stats["var_micro"]),
        "equal_task_stderr_pct": f'{100 * sqrt(stats["var_macro"]):.8f}',
        "trial_weighted_stderr_pct": f'{100 * sqrt(stats["var_micro"]):.8f}',
    }


def read_source(root, path):
    data = (root / path).read_bytes()
    require(
        data == subprocess.check_output(["git", "-C", str(root), "show", f"{REV}:{path}"]),
        f"Source does not match pinned Git object: {path}",
    )
    return data, {"path": path, "bytes": len(data), "sha256": sha256(data).hexdigest()}


def study(root):
    require(
        subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
        == REV,
        "Wrong upstream revision",
    )
    sources, reports = [], []
    for path in (METRICS, STATIC):
        _, receipt = read_source(root, path)
        sources.append(receipt)
    paths = sorted(
        str(p.relative_to(root)) for p in (root / "leaderboard/submissions").glob("*.json")
    )
    require(len(paths) == 20, "Expected 20 submissions")
    for path in paths:
        data, source = read_source(root, path)
        sources.append(source)
        submission = json.loads(data, parse_float=F)
        metrics = submission["metrics"]
        roster = submission["trials"]
        require(
            len(roster) == len(set(roster)) == metrics["n_trials"], "Trial identity census mismatch"
        )
        selected = {
            key: metrics[key]
            for key in (
                "n_trials",
                "accuracy",
                "accuracy_stderr",
                *(f"pass_at_{k}" for k in range(2, 6)),
            )
        }
        candidates = recover(selected)
        accepted = [serial_candidate(*x) for x in candidates if x[2]]
        require(len(accepted) == 1, "Histogram not uniquely identified; do not infer")
        reports.append(
            {
                "submission": Path(path).stem,
                "reported_metrics": {
                    k: v if type(v) is int else str(v) for k, v in selected.items()
                },
                "all_accuracy_passk_candidates": [serial_candidate(*x) for x in candidates],
                "unique_histogram": accepted[0],
            }
        )
    return {
        "schema": "terminalbench-2.1-repeat-histogram.v1",
        "github_revision": REV,
        "assumptions": "89 fixed tasks; at least 5 trials per task; published metric definitions and decimal rounding",
        "sources": sources,
        "submissions": reports,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    args = parser.parse_args()
    print(json.dumps(study(args.repository), sort_keys=True, indent=2))
