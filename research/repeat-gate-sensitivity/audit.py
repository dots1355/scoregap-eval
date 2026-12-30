"""Aggregate-only diagnostic using the pinned published repeat histogram receipt."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from gate import encode, margin_bounds, screening

SOURCE_SHA = "2d7c41b99fadc8957020cca5d6e8eb10bd19cd188460a2872ef44188da1927f1"
SOURCE_COMMIT = "633333298dd708fea0a6077ec30f41f355ccad9d"


def analyze(raw):
    if sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError("wrong source receipt")
    source = json.loads(raw)
    rows = []
    for r in source["submissions"]:
        if r["reported_metrics"]["n_trials"] != 445:
            continue
        hist = r["unique_histogram"]["histogram"]
        if sum(x["tasks"] for x in hist) != 89 or any(x["attempts"] != 5 for x in hist):
            raise ValueError("unexpected balanced roster")
        high = sum(x["tasks"] for x in hist if x["failures"] <= 2)
        rows.append({"configuration": r["submission"], "high": high, "low": 89 - high})
    if len(rows) != 19 or len({r["configuration"] for r in rows}) != 19:
        raise ValueError("unexpected configuration count")

    cases = []
    for a in rows:
        others = [r for r in rows if r != a]
        for b, c in combinations(others, 2):
            low, high = margin_bounds(89, a["low"], [b["high"], c["high"]])
            cases.append(
                {
                    "target": a["configuration"],
                    "comparators": [b["configuration"], c["configuration"]],
                    "lower": low,
                    "upper": high,
                }
            )

    iid = []
    for p in ("1/10", "1/4", "2/5", "1/2", "3/5", "3/4", "9/10"):
        for k in (1, 2, 5):
            iid.append({"equal_p": p, "comparators": k, **screening(5, 2, 3, p, [p] * k)})

    endpoint_counts = Counter((c["lower"], c["upper"]) for c in cases)
    example_names = (
        "2026-05-01-gemini-gemini-3-pro-preview-high-gemini-cli",
        "2026-05-05-gemini-gemini-3-1-pro-preview-high-gemini-cli",
        "2026-05-01-glm-5-1-max-claude-code",
    )
    examples = [
        c
        for c in cases
        if c["target"] in example_names[:2]
        and set(c["comparators"]) == set(example_names) - {c["target"]}
    ]
    return {
        "schema": "repeat-gate-sensitivity.v1",
        "source_commit": SOURCE_COMMIT,
        "source_sha256": SOURCE_SHA,
        "scope": "19 balanced archived configurations; one uneven-repeat configuration excluded; anonymous margins only",
        "gate": "target at most 2/5 successes, either of two comparators at least 3/5",
        "configurations": rows,
        "role_assignments": len(cases),
        "endpoint_histogram": [
            {"lower": lo, "upper": hi, "assignments": n}
            for (lo, hi), n in sorted(endpoint_counts.items())
        ],
        "point_identified": sum(c["lower"] == c["upper"] for c in cases),
        "zero_possible": sum(c["lower"] == 0 for c in cases),
        "all_target_low_possible": sum(
            c["upper"] == next(r["low"] for r in rows if r["configuration"] == c["target"])
            for c in cases
        ),
        "assignment_list_sha256": sha256(
            json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "examples": examples,
        "iid_sensitivity": iid,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source_receipt", type=Path)
    args = p.parse_args()
    print(
        json.dumps(
            analyze(args.source_receipt.read_bytes()), default=encode, indent=2, sort_keys=True
        )
    )
