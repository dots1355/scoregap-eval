"""Compare published benchmark versions without executing task content."""
import argparse
import ast
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq

REV = "2d52cb3df914a3fcf80c7f66738b3a88ae37fc50"
SHA = {
    "v1": "c8cd7115496ad4e9a8b21d088cef576a65bf821bb542b24336f13f714cef13f8",
    "default": "1067f72c1f43bbc578276888625db3b836cebb535546c9eaf824c5d5dd104a7f",
    "hard": "abe9b2280ae470ae5742698979855e40ecc5c83c7aa6c679afb4ee964e951d3c",
}
TEXT = ("problem_statement", "requirements", "interface")
LISTS = ("fail_to_pass", "pass_to_pass", "selected_test_files_to_run")
FLAGS = ("prompt_strip", "test_sets", "test_patch", "reference_patch")


def parse_list(value, legacy=False):
    try:
        values = json.loads(value)
    except json.JSONDecodeError:
        if not legacy:
            raise
        values = ast.literal_eval(value)
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
        raise ValueError("expected a list of strings")
    if len(values) != len(set(values)):
        raise ValueError("duplicate list members")
    return values


def index(rows):
    result = {}
    for row in rows:
        key = row["instance_id"]
        if not isinstance(key, str) or not key or key in result:
            raise ValueError("invalid or duplicate instance ID")
        result[key] = row
    return result


def load(directory, config):
    path = directory / (config + ".parquet")
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA[config]:
        raise ValueError(f"hash mismatch: {config}")
    return index(pq.read_table(path).to_pylist())


def selection_interval(n, m, s):
    """Sharp retained count interval under fixed binary outcomes, no rerun."""
    if not all(type(x) is int for x in (n, m, s)) or not (0 < m <= n and 0 <= s <= n):
        raise ValueError("invalid population, retained or success count")
    return max(0, s - (n - m)), min(s, m)


def compare(old, new, hard):
    if not new.keys() <= old.keys() or not hard.keys() <= new.keys():
        raise ValueError("not a nested roster")
    if any(hard[k] != new[k] for k in hard):
        raise ValueError("hard subset row differs")
    if {k for k, v in new.items() if v["hard"]} != hard.keys():
        raise ValueError("hard flags differ from subset")
    if any(old[k][f] != new[k][f] for k in new for f in ("repo", "repo_language", "base_commit")):
        raise ValueError("task identity changed")
    for dataset, legacy in ((old, True), (new, False), (hard, False)):
        for row in dataset.values():
            for field in LISTS:
                parse_list(row[field], legacy)
    raw = Counter()
    text_changes = {f: Counter() for f in TEXT}
    list_changes = {f: Counter() for f in LISTS}
    joints = {"all": Counter(), "hard": Counter()}
    for k, y in new.items():
        x = old[k]
        for f in x:
            raw[f] += x[f] != y[f]
        prompt = False
        tests = False
        for f in TEXT:
            text_changes[f]["raw"] += x[f] != y[f]
            changed = x[f].strip() != y[f].strip()
            text_changes[f]["strip"] += changed
            text_changes[f]["whitespace_collapsed"] += x[f].split() != y[f].split()
            prompt |= changed
        for f in LISTS:
            a, b = parse_list(x[f], True), parse_list(y[f])
            list_changes[f]["sequence"] += a != b
            list_changes[f]["set"] += set(a) != set(b)
            list_changes[f]["order_only"] += a != b and set(a) == set(b)
            tests |= set(a) != set(b)
        token = "".join(str(int(v)) for v in (prompt, tests, x["test_patch"] != y["test_patch"], x["patch"] != y["patch"]))
        joints["all"][token] += 1
        if k in hard:
            joints["hard"][token] += 1

    composition = {}
    for f in ("repo", "repo_language"):
        counts = [Counter(r[f] for r in d.values()) for d in (old, new, hard)]
        composition[f] = {k: [c[k] for c in counts] for k in sorted(counts[0])}
    n, m = len(old), len(new)
    examples = {}
    for s in (0, n // 4, n // 2, 3 * n // 4, n):
        lo, hi = selection_interval(n, m, s)
        examples[str(s)] = {"retained_passes": [lo, hi],
                            "retained_score": [str(Fraction(lo, m)), str(Fraction(hi, m))]}
    return {"roster": [n, m, len(hard)], "dropped": n - m,
            "raw_field_changes": dict(raw), "prompt_fields": text_changes,
            "list_fields": list_changes, "joint_flag_order": FLAGS,
            "joint_counts": joints, "composition_v1_v2_hard": composition,
            "fixed_outcome_examples": examples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="directory of three pinned parquet files")
    args = parser.parse_args()
    old, new, hard = (load(args.data, c) for c in ("v1", "default", "hard"))
    print(json.dumps({"source_revision": REV, "source_sha256": SHA,
                      **compare(old, new, hard)}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
