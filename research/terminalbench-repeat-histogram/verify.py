"""Independent integer-programming uniqueness check of published histograms."""

import argparse
from fractions import Fraction as F
from hashlib import sha256
import json
from math import ceil, comb, floor, lcm
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


def verify_one(report, source):
    metrics = source["metrics"]
    reported = report["reported_metrics"]
    assert all(F(metrics[k]) == F(v) for k, v in reported.items())
    total = int(metrics["n_trials"])
    task_count = 89
    types = [(n, c) for n in range(5, 5 + total - 445 + 1) for c in range(n + 1)]
    rows, lower, upper = [], [], []

    def add(coef, lo, hi):
        scale = lcm(*(v.denominator for v in coef))
        rows.append([int(x * scale) for x in coef])
        lower.append(ceil(lo * scale))
        upper.append(floor(hi * scale))

    add([F(1) for _ in types], F(task_count), F(task_count))
    add([F(n) for n, c in types], F(total), F(total))
    p = F(metrics["accuracy"])
    add([F(100 * c, total) for n, c in types], p - F(1, 200), p + F(1, 200))
    for k in range(2, 6):
        p = F(metrics[f"pass_at_{k}"])
        add(
            [(1 - F(comb(n - c, k), comb(n, k))) / task_count for n, c in types],
            p - F(1, 20000),
            p + F(1, 20000),
        )
    se = F(metrics["accuracy_stderr"])
    add(
        [F(10000 * c * (n - c), task_count**2 * n**2 * (n - 1)) for n, c in types],
        max(F(0), se - F(1, 200)) ** 2,
        (se + F(1, 200)) ** 2,
    )
    matrix = np.array(rows, dtype=np.int64)
    low = np.array(lower, dtype=np.int64)
    high = np.array(upper, dtype=np.int64)
    histogram = report["unique_histogram"]["histogram"]
    expected = {(r["attempts"], r["attempts"] - r["failures"]): r["tasks"] for r in histogram}
    assert len(expected) == len(histogram) and set(expected) <= set(types)
    assert sum(expected.values()) == task_count
    checks = 0
    for i, key in enumerate(types):
        for sign in (1, -1):
            objective = np.zeros(len(types))
            objective[i] = sign
            fit = milp(
                objective,
                integrality=np.ones(len(types)),
                bounds=Bounds(np.zeros(len(types)), np.full(len(types), task_count)),
                constraints=LinearConstraint(matrix, low, high),
                options={"mip_rel_gap": 0},
            )
            assert fit.success and fit.mip_gap == 0, fit.message
            witness = np.rint(fit.x).astype(np.int64)
            assert np.max(np.abs(fit.x - witness)) < 1e-6
            assert np.all(witness >= 0) and np.all(low <= matrix @ witness)
            assert np.all(matrix @ witness <= high)
            assert witness[i] == expected.get(key, 0), (report["submission"], key, sign)
            checks += 1
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    for row in receipt["sources"]:
        data = (args.repository / row["path"]).read_bytes()
        assert len(data) == row["bytes"] and sha256(data).hexdigest() == row["sha256"]
    submissions = {p.stem: p for p in (args.repository / "leaderboard/submissions").glob("*.json")}
    assert len(submissions) == len(receipt["submissions"]) == 20
    assert set(submissions) == {r["submission"] for r in receipt["submissions"]}
    count = 0
    for r in receipt["submissions"]:
        source = json.loads(submissions[r["submission"]].read_text(), parse_float=F)
        count += verify_one(r, source)
    print(f"Verified uniqueness with {count} independent integer-programming extrema.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Cannot disable verification assertions")
    main()
