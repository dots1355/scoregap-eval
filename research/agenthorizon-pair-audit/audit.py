"""Aggregate-only audit of the legacy AgentHorizon paired label release."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256, sha1
from itertools import product
import json
from pathlib import Path
import subprocess

HF_REV = "c9fcd9fd857657cb86ae2b3cc35ea2271889bec1"
GH_REV = "ffd887315b22f919758a3b3e70953658f2dcf588"
LABEL_FILES = (
    (
        "AgentHorizon.jsonl",
        "66d2d9502180f2120c0833bf93392ba93de03eedb56aeaa901a4fa1628b721a9",
        "7cc0666da87e57c7c8ab589dc6d81f43a2009e87",
        605,
    ),
    (
        "AgentHorizon-Simple.jsonl",
        "64b8af8b2066f9bcf92bb8c161b3713e1fabe2b12c3c5d991a860bc9a5b94ed4",
        "f033fcabbdc7653101c394deadfd19eceb283dcb",
        768,
    ),
)
SUPPLEMENT = "docs/supplementary-results.md"
SUPPLEMENT_SHA = "3eb0f4d68e2427f0fa3bc78259665ec76ec7292a212631077393262e30e0e554"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(items):
    out = {}
    for k, v in items:
        require(k not in out, "Duplicate JSON key")
        out[k] = v
    return out


def load_labels(root):
    splits = []
    receipts = []
    for name, digest, blob, n in LABEL_FILES:
        data = (root / name).read_bytes()
        require(sha256(data).hexdigest() == digest, f"Unexpected label bytes: {name}")
        require(
            sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == blob, "Git blob mismatch"
        )
        rows = [json.loads(line, object_pairs_hook=unique_keys) for line in data.splitlines()]
        require(len(rows) == n, "Unexpected label count")
        splits.append(rows)
        receipts.append({"path": name, "bytes": len(data), "sha256": digest, "git_blob": blob})
    return splits, receipts


def audit_pairs(splits):
    # With verified reciprocal degree-one negative edges, each pair is exactly
    # two deliverable IDs. This conservative audit does not assume UUIDs alone
    # establish independence, and does not examine screenshots or instructions.
    ids = set()
    neg = {}
    pos = {}
    counts = []
    for i, rows in enumerate(splits):
        c = Counter()
        for row in rows:
            require(
                set(row)
                == {
                    "trajectory_id",
                    "label",
                    "instruction_id",
                    "instruction_source",
                    "steps_id",
                    "steps_source",
                    "mistake_type",
                },
                "Unexpected label schema",
            )
            require(all(isinstance(v, str) for v in row.values()), "Nonstring field")
            uid, a, b, label = (
                row[k] for k in ("trajectory_id", "instruction_id", "steps_id", "label")
            )
            require(uid and a and b and uid not in ids, "Duplicate/empty identity")
            ids.add(uid)
            c[label] += 1
            if label == "positive":
                require(
                    a == b
                    and b not in pos
                    and not row["instruction_source"]
                    and not row["steps_source"]
                    and not row["mistake_type"],
                    "Invalid matched row",
                )
                pos[b] = i
            else:
                require(
                    label == "negative"
                    and a != b
                    and b not in neg
                    and {row["instruction_source"], row["steps_source"]} == {"parent", "child"},
                    "Invalid crossed row",
                )
                neg[b] = (a, i)
        counts.append({"positive": c["positive"], "negative": c["negative"]})
    require(
        all(a in neg and neg[a][0] == b for b, (a, _) in neg.items()), "Missing reciprocal edge"
    )
    require(set(pos) <= set(neg), "Positive without negative for same recording")
    group_counts = [Counter(), Counter()]

    def family(b):
        return tuple(sorted((b, neg[b][0])))

    for i, rows in enumerate(splits):
        for r in rows:
            group_counts[i][family(r["steps_id"])] += 1
    sizes = Counter(
        group_counts[0][k] + group_counts[1][k] for k in set(group_counts[0]) | set(group_counts[1])
    )
    shapes = Counter(
        (group_counts[0][k], group_counts[1][k])
        for k in set(group_counts[0]) | set(group_counts[1])
    )
    common = group_counts[0].keys() & group_counts[1].keys()
    cross_fields = {}
    for field in ("instruction_id", "steps_id"):
        a = {r[field] for r in splits[0]}
        b = {r[field] for r in splits[1]}
        cross_fields[field] = {
            "distinct_shared": len(a & b),
            "rows_in_A": sum(r[field] in b for r in splits[0]),
            "rows_in_B": sum(r[field] in a for r in splits[1]),
        }
    matrix = [[0, 0], [0, 0]]
    unmatched = [0, 0]
    for b, (_, j) in neg.items():
        if b in pos:
            matrix[pos[b]][j] += 1
        else:
            unmatched[j] += 1
    require([sum(r) for r in matrix] == [x["positive"] for x in counts], "Positive matrix mismatch")
    require(
        [sum(r[j] for r in matrix) + unmatched[j] for j in range(2)]
        == [x["negative"] for x in counts],
        "Negative matrix mismatch",
    )
    return {
        "counts": counts,
        "families": len(set(group_counts[0]) | set(group_counts[1])),
        "families_in_A": len(group_counts[0]),
        "families_in_B": len(group_counts[1]),
        "shared_families": len(common),
        "family_rows_in_shared": [sum(g[k] for k in common) for g in group_counts],
        "family_size_histogram": dict(sorted(sizes.items())),
        "family_split_histogram": {f"{a}/{b}": k for (a, b), k in sorted(shapes.items())},
        "distinct_recordings": len(neg),
        "matched_recording_contrasts": len(pos),
        "cross_split_origins": cross_fields,
        "matched_pair_matrix": matrix,
        "unmatched_negative_counts": unmatched,
    }


def feasible_counts(percent, denominator):
    target = Decimal(percent)
    return [
        k
        for k in range(denominator + 1)
        if (Decimal(k) * 100 / denominator).quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
        == target
    ]


def bounds(matrix, unmatched, pc, nc):
    # pc and nc are within-class correct counts in the two difficulty subsets.
    cap = [sum(row[j] for row in matrix) + unmatched[j] for j in (0, 1)]
    require(
        all(0 <= pc[i] <= sum(matrix[i]) and 0 <= nc[i] <= cap[i] for i in (0, 1)),
        "Infeasible correct counts",
    )
    low, high = None, None
    for x, y in product(
        *(range(max(0, pc[i] - matrix[i][1]), min(pc[i], matrix[i][0]) + 1) for i in (0, 1))
    ):
        p = [x + y, sum(pc) - x - y]
        # Of cap[j] negatives, p[j] have a correct positive counterpart.
        # Fréchet count bounds within each column, including unmatched negatives.
        lo = sum(max(0, p[j] + nc[j] - cap[j]) for j in (0, 1))
        hi = sum(min(p[j], nc[j]) for j in (0, 1))
        low = lo if low is None else min(low, lo)
        high = hi if high is None else max(high, hi)
    require(low is not None, "No feasible allocation")
    return [low, high]


def parse_supplement(root):
    require(
        subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"]).decode().strip()
        == GH_REV,
        "Unexpected supplementary source revision",
    )
    text = (root / SUPPLEMENT).read_bytes()
    require(sha256(text).hexdigest() == SUPPLEMENT_SHA, "Unexpected source bytes")
    require(
        text == subprocess.check_output(["git", "-C", str(root), "show", f"{GH_REV}:{SUPPLEMENT}"]),
        "Supplement differs from Git object",
    )
    sections = [{}, {}]
    i = -1
    for line in text.decode().splitlines():
        if line.startswith("## Full model-interface grid:"):
            i += 1
        if line.startswith("## Full-benchmark"):
            break
        if i not in (0, 1) or not line.startswith("| "):
            continue
        fields = [x.strip() for x in line.split("|")[1:-1]]
        if len(fields) == 10 and fields[2].replace(".", "", 1).isdigit():
            key = tuple(fields[:2])
            require(key not in sections[i], "Duplicate model-interface row")
            sections[i][key] = fields[2:5]
    require(
        len(sections[0]) == len(sections[1]) == 15 and sections[0].keys() == sections[1].keys(),
        "Unexpected legacy table coverage",
    )
    return sections


def study(label_root, gh_root):
    rows, receipts = load_labels(label_root)
    paired = audit_pairs(rows)
    sections = parse_supplement(gh_root)
    ns = tuple(paired["counts"][i][label] for i in (0, 1) for label in ("positive", "negative"))
    reports = []
    for model in sorted(sections[0]):
        values = sections[0][model][1:] + sections[1][model][1:]
        counts = [feasible_counts(v, n) for v, n in zip(values, ns)]
        require(
            all(len(options) == 1 for options in counts), "Non-unique rounded count; do not infer"
        )
        a, b, c, d = [x[0] for x in counts]
        reported_balanced = [sections[i][model][0] for i in (0, 1)]
        for i, (pcount, ncount) in enumerate(((a, b), (c, d))):
            exact = 50 * (Decimal(pcount) / ns[2 * i] + Decimal(ncount) / ns[2 * i + 1])
            require(
                exact.quantize(Decimal(".1"), rounding=ROUND_HALF_UP)
                == Decimal(reported_balanced[i]),
                "Recovered class counts disagree with reported balanced accuracy",
            )
        range_ = bounds(
            paired["matched_pair_matrix"], paired["unmatched_negative_counts"], [a, c], [b, d]
        )
        reports.append(
            {
                "model": model[0],
                "interface": model[1],
                "reported_class_percentages": values,
                "reported_balanced_accuracy": reported_balanced,
                "recovered_correct_counts": [a, b, c, d],
                "joint_correct_bounds": range_,
            }
        )
    return {
        "schema": "agenthorizon-legacy-pair-audit.v1",
        "hf_revision": HF_REV,
        "github_revision": GH_REV,
        "label_sources": receipts,
        "supplement_sha256": SUPPLEMENT_SHA,
        "scope": "legacy Qwen-defined 605/768 difficulty partition; not the revised held-out development partition",
        "paired": paired,
        "reported_runs": reports,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("label_dir", type=Path)
    p.add_argument("repository", type=Path)
    args = p.parse_args()
    print(json.dumps(study(args.label_dir, args.repository), indent=2, sort_keys=True))
