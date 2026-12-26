"""Compare paired audit with the published, pinned OpenR1 aggregate.

Reads the 39 exact local projections; no network requests or row export.
Run from the repo root: python -m examples.paired.verify_openr1 PROJECTION_DIR
"""
import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path

from scoregap.paired import PairAudit


AGGREGATE = Path(__file__).resolve().parents[2] / "research/openr1-label-audit/aggregate.json"
AGGREGATE_SHA256 = "a9de56e4775478498818e14776531d44912386fc2438d2ea34253d3113493d79"
HEADS = ("math_verify_answer", "math_verify_reparsed_answer", "llama_verification")


def require_equal(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: mismatch")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify(directory):
    data = AGGREGATE.read_bytes()
    require_equal(sha256(data), AGGREGATE_SHA256, "published aggregate SHA-256")
    published = json.loads(data)
    sources = {s["shard"]: s["projected_sha256"] for s in published["sources"]}
    require_equal(set(sources), {f"data/train-{i:05d}-of-00039.parquet"
                                 for i in range(39)}, "shard names")
    expected = published["total"]
    pairs = {pair: PairAudit() for pair in itertools.combinations(HEADS, 2)}
    for i in range(39):
        data = (directory / f"shard{i}.json").read_bytes()
        require_equal(sha256(data), sources[f"data/train-{i:05d}-of-00039.parquet"],
                      f"projection {i} SHA-256")
        for row in json.loads(data):
            n = row["generations_count"]
            if type(n) is not int or n < 1:
                raise ValueError("invalid retained slot count")
            labels = {}
            for head in HEADS:
                raw = (row["correctness"] or {}).get(head)
                if raw is None:
                    raw = [None] * n
                if (not isinstance(raw, list) or len(raw) != n
                        or any(x is not None and type(x) is not bool for x in raw)):
                    raise ValueError("invalid label array")
                labels[head] = ["unknown" if x is None else "pass" if x else "fail"
                                for x in raw]
            for (a, b), audit in pairs.items():
                audit.add(labels[a], labels[b])

    reports = {}
    checks = 0
    for pair, audit in pairs.items():
        r = audit.report()
        p = "__".join(pair)
        comparisons = {"groups": r["groups"], "slots": r["slots"]}
        for i, x in enumerate(("fail", "pass")):
            for j, y in enumerate(("fail", "pass")):
                comparisons[f"{p}:slot_{i}{j}"] = r["both_known_slot_pairs"][x][y]
                comparisons[f"common_complete:{p}:slot_{i}{j}"] = (
                    r["both_complete_group_slot_pairs"][x][y])
        for i, x in enumerate(("nonmixed", "mixed")):
            for j, y in enumerate(("nonmixed", "mixed")):
                comparisons[f"{p}:group_{i}{j}"] = r["both_complete_group_mixed_pairs"][x][y]
        for endpoint in ("min", "max"):
            comparisons[f"{p}:retained_roster_slot_disagreement_{endpoint}"] = (
                r["slot_completion_bounds"]["disagreements"][endpoint])
            comparisons[f"{p}:retained_roster_mixed_disagreement_{endpoint}"] = (
                r["mixed_status_completion_bounds"]["disagreements"][endpoint])
        # This frozen export has the same paired-known and common-complete
        # slot scope for these three heads. Check it before comparing offsets.
        require_equal(r["both_known_slots"], expected["common_known_slots"],
                      f"{p}: common known slot count")
        require_equal(r["both_known_slot_pairs"], r["both_complete_group_slot_pairs"],
                      f"{p}: paired-known vs complete group slot scope")
        comparisons[f"{p}:any_disagreement"] = r["both_complete_groups_with_any_slot_disagreement"]
        comparisons[f"common_complete:{p}:within_group_cancelled_slots"] = (
            r["both_known_slot_offset"]["within_groups"])
        for key, actual in comparisons.items():
            require_equal(actual, expected[key], key)
        checks += len(comparisons) + 2
        reports[p] = {
            "known_slots": r["both_known_slots"],
            "complete_groups": r["both_complete_groups"],
            "slot_disagreements": r["slot_completion_bounds"]["disagreements"],
            "mixed_disagreements": r["mixed_status_completion_bounds"]["disagreements"],
        }
    return {"projection_count": 39, "aggregate_sha256": AGGREGATE_SHA256,
            "aggregate_checks": checks, "pairs": reports,
            "scope": "pinned retained labels, not independent answer truth or training use"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projection_directory", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.projection_directory), indent=2))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"verify_openr1: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
