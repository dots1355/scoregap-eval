"""Independent aggregate verification using integer programming and explicit sets.

Requires SciPy only for this verifier, not for the main tool.
"""

from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


def solve(a, b, c, maximize):
    # One cardinality for each membership pattern in (target-low, B-high, C-high).
    patterns = list(product((0, 1), repeat=3))
    matrix = np.array([[1] * 8, *zip(*patterns)], dtype=int)
    margins = np.array([89, a, b, c])
    objective = np.array([int(x and (y or z)) for x, y, z in patterns])
    out = milp(
        -objective if maximize else objective,
        integrality=np.ones(8),
        bounds=Bounds(0, 89),
        constraints=LinearConstraint(matrix, margins, margins),
        options={"mip_rel_gap": 0.0},
    )
    if not out.success:
        raise RuntimeError(out.message)
    rounded = np.rint(out.x).astype(int)
    assert np.max(np.abs(out.x - rounded)) < 1e-6
    assert np.all(rounded >= 0) and np.array_equal(matrix @ rounded, margins)
    value = int(objective @ rounded)
    assert abs(out.fun - (-value if maximize else value)) < 1e-6
    return value


def verify(source, result):
    assert (
        sha256(source).hexdigest()
        == result["source_sha256"]
        == ("2d7c41b99fadc8957020cca5d6e8eb10bd19cd188460a2872ef44188da1927f1")
    )
    seen = {}
    for row in json.loads(source)["submissions"]:
        counts = [r for r in row["unique_histogram"]["histogram"] if r["tasks"]]
        if sum(r["tasks"] * r["attempts"] for r in counts) != 445:
            continue
        assert all(r["attempts"] == 5 for r in counts)
        passes = sum(r["tasks"] for r in counts if 5 - r["failures"] >= 3)
        seen[row["submission"]] = (89 - passes, passes)
    assert seen == {r["configuration"]: (r["low"], r["high"]) for r in result["configurations"]}
    cache, cases = {}, []
    for name, (a, _) in seen.items():
        for b, c in combinations([x for x in seen if x != name], 2):
            key = a, min(seen[b][1], seen[c][1]), max(seen[b][1], seen[c][1])
            if key not in cache:
                cache[key] = solve(*key, False), solve(*key, True)
            lo, hi = cache[key]
            cases.append({"target": name, "comparators": [b, c], "lower": lo, "upper": hi})
    digest = sha256(json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert digest == result["assignment_list_sha256"]
    assert len(cases) == result["role_assignments"]
    histogram = Counter((x["lower"], x["upper"]) for x in cases)
    assert histogram == {
        (x["lower"], x["upper"]): x["assignments"] for x in result["endpoint_histogram"]
    }
    assert sum(x["lower"] == x["upper"] for x in cases) == result["point_identified"]
    assert sum(x["lower"] == 0 for x in cases) == result["zero_possible"]
    assert (
        sum(x["upper"] == seen[x["target"]][0] for x in cases) == result["all_target_low_possible"]
    )
    assert all(x in cases for x in result["examples"])
    # Independent bit-level probabilities: enumerate five individual draws,
    # then enumerate comparator gate status combinations instead of a CDF.
    for row in result["iid_sensitivity"]:
        p = F(row["equal_p"])
        k = row["comparators"]
        low = F(0)
        for bits in product((0, 1), repeat=5):
            weight = F(1)
            for bit in bits:
                weight *= p if bit else 1 - p
            if sum(bits) <= 2:
                low += weight
        high = 1 - low
        prob = F(0)
        for statuses in product((0, 1), repeat=k):
            if any(statuses):
                w = low
                for status in statuses:
                    w *= high if status else low
                prob += w
        assert F(row["target_low_probability"]) == low
        assert [F(x) for x in row["comparator_high_probabilities"]] == [high] * k
        assert F(row["independent_gate_probability"]) == prob
        assert F(row["independent_two_batch_joint_probability"]) == prob * prob
        assert F(row["independent_confirmation_given_screened"]) == prob
        assert F(row["arbitrary_cross_model_dependence_lower"]) == 0
        assert F(row["arbitrary_cross_model_dependence_upper"]) == min(low, k * high)
    assert {(r["equal_p"], r["comparators"]) for r in result["iid_sensitivity"]} == {
        (p, k) for p in ("1/10", "1/4", "2/5", "1/2", "3/5", "3/4", "9/10") for k in (1, 2, 5)
    }
    assert len(result["iid_sensitivity"]) == 21
    print(
        f"Verified {len(cases)} assignments, {len(cache)*2} distinct integer-program endpoints, and 21 exact probability rows."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("verification assertions must be enabled")
    if len(sys.argv) != 3:
        raise SystemExit("usage: python verify.py SOURCE_RECEIPT RESULT")
    verify(Path(sys.argv[1]).read_bytes(), json.loads(Path(sys.argv[2]).read_text()))
