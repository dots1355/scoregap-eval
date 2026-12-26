"""Aggregate label semantics audit of the pinned Qwen/ProcessBench release.

First-error annotation does not label local correctness after that error.
No raw problems, solutions, IDs or text are emitted.
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

REVISION = "3bdcd5371ed567559a78f559c01c13a6deee7604"
SPLITS = {"gsm8k": (400, "fb1c59dfd1e83e1c5a48dbe598db27e4bc0b8bc524a09445f2d4b69178f61349"),
          "math": (1000, "60cb0d7a69cbec98d43cf50855b9b7e7294599c3c9a24bdd031abd18c3b6b136"),
          "olympiadbench": (1000, "e9d801c9f3c03f949adbfa08e90cb21ad85c0b9224bc5e98326f8215c218aa55"),
          "omnimath": (1000, "e8d7cf4512c82168dae2fe48b1718069a3002e7910af1d180a27ee0d9948ba47")}
FIELDS = {"id", "generator", "problem", "steps", "final_answer_correct", "label"}


def step_counts(n, first, final):
    """Local correctness known from the first-error annotation, not suffix truth."""
    if (type(n) is not int or n <= 0 or type(first) is not int
            or not -1 <= first < n or type(final) is not bool):
        raise ValueError("invalid step count, first-error index or final-answer label")
    positive = n if first == -1 else first
    negative = int(first != -1)
    unknown = n - positive - negative
    return Counter({
        "traces": 1, "steps": n, "local_positive": positive,
        "local_negative": negative, "local_unknown_suffix": unknown,
        "process_clean": int(first == -1), "final_positive": int(final),
        "final_positive_process_error": int(final and first != -1),
        "final_negative_process_clean": int(not final and first == -1),
        # Incorrect to treat these as LOCAL labels; valid alternative target
        # definitions may intentionally use prefix or eventual outcome.
        "final_broadcast_known_contradictions": negative if final else positive,
        "clean_trace_broadcast_known_contradictions": positive if negative else 0,
        "prefix_invalid_suffix_imputed": unknown,
    })


def group_summary(groups):
    sizes = Counter(map(len, groups.values()))
    repeated = [values for values in groups.values() if len(values) > 1]
    any_mixed = lambda values, index: len({value[index] for value in values}) > 1
    return {
        "groups": len(groups),
        "size_histogram": dict(sorted(sizes.items())),
        "repeated_groups": len(repeated),
        "repeated_rows": sum(map(len, repeated)),
        "mixed_final_groups": sum(any_mixed(values, 0) for values in repeated),
        "mixed_process_groups": sum(any_mixed(values, 1) for values in repeated),
        "mixed_status_disagreement_groups": sum(any_mixed(values, 0) != any_mixed(values, 1)
                                               for values in repeated),
        "identical_trace_extra_rows": sum(len(values) - len({v[2] for v in values})
                                           for values in groups.values()),
    }


def audit(directory):
    total, strata, depth, ids, all_problems = Counter(), defaultdict(Counter), defaultdict(Counter), set(), defaultdict(set)
    split_reports = {}
    for split, (expected, fingerprint) in SPLITS.items():
        raw = (directory / f"{split}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != fingerprint:
            raise ValueError(f"{split}: source hash mismatch")
        rows = json.loads(raw)
        if len(rows) != expected:
            raise ValueError(f"{split}: unexpected row count")
        groups, same_generator = defaultdict(list), defaultdict(list)
        counts = Counter()
        for row in rows:
            if (not isinstance(row, dict) or set(row) != FIELDS
                    or any(not isinstance(row[k], str) or not row[k] for k in ("id", "problem", "generator"))
                    or not isinstance(row["steps"], list)
                    or any(not isinstance(step, str) or not step for step in row["steps"])):
                raise ValueError(f"{split}: invalid row schema")
            if row["id"] in ids:
                raise ValueError("duplicate row ID")
            ids.add(row["id"])
            n, first, final = len(row["steps"]), row["label"], row["final_answer_correct"]
            c = step_counts(n, first, final)
            counts.update(c)
            strata[split, str(final).lower()].update(c)
            for i in range(n):
                pos = str(i) if i < 5 else "5-9" if i < 10 else "10+"
                state = "positive" if first == -1 or i < first else "negative" if i == first else "unknown"
                depth[split, pos][state] += 1
            key = row["problem"]
            val = (final, first == -1, tuple(row["steps"]))
            groups[key].append(val)
            same_generator[key, row["generator"]].append(val)
            all_problems[key].add(split)
        total.update(counts)
        split_reports[split] = {"sha256": fingerprint, "counts": dict(counts),
                                "exact_problem_groups": group_summary(groups),
                                "exact_problem_generator_groups": group_summary(same_generator)}
    return {
        "schema_version": 1,
        "revision": REVISION,
        "scope": "selected published test traces; no original rollout roster or new human judgment",
        "splits": split_reports,
        "total": dict(total),
        "by_split_final_answer_label": [{"split": split, "final_answer_correct": status == "true",
                                         **dict(c)} for (split, status), c in sorted(strata.items())],
        "by_split_step_position": [{"split": split, "position": pos,
                                    **{k:c[k] for k in ("positive", "negative", "unknown")}}
                                   for (split, pos), c in sorted(depth.items())],
        "exact_problem_text_cross_split_count": sum(len(v) > 1 for v in all_problems.values()),
        "limits": [
            "Local step labels are derived from the earliest-error annotation only, not independent stepwise adjudication.",
            "Suffix local correctness is unidentified. Prefix-ever-error and final-outcome targets are distinct and may legitimately label the suffix.",
            "Final-answer correctness is a published automated label, not independently verified truth.",
            "Source purposely balanced final outcomes and removed unresolved annotations and rare final-negative/process-clean rows; no population inference.",
            "Exact problem/generator groups are retrospective cohorts, not planned or independent repeated rollouts.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.directory), indent=2))


if __name__ == "__main__":
    main()
