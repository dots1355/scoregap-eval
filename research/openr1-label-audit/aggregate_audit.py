"""Independent aggregation of projected label arrays by source shard, family and size.

The scoped roster is declared retained generations, NOT original rollout attempts.
This intentionally stops on malformed arrays rather than interpreting them as zero.
"""
import argparse
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

HEADS = ("math_verify_answer", "math_verify_reparsed_answer", "llama_verification")
PAIRS = tuple(itertools.combinations(HEADS, 2))


@lru_cache(maxsize=None)
def bounds(labels):
    """Enumerate every binary completion for each distinct label pattern."""
    unknown = labels.count(None)
    missing = [i for i, label in enumerate(labels) if label is None]
    mixed = set()
    for values in itertools.product((False, True), repeat=unknown):
        resolved = list(labels)
        for i, value in zip(missing, values):
            resolved[i] = value
        mixed.add(int(len(set(resolved)) == 2))
    return min(mixed), max(mixed)


def possible_disagreement(x, y):
    """Sharp binary mixed-status disagreement bounds for independent completions."""
    ax, bx = bounds(x)
    ay, by = bounds(y)
    # Status per group is binary; the two feasible status sets are intervals.
    return int(bx < ay or by < ax), int(ax < by or ay < bx)


def add_common_pair(counts, prefix, x, y):
    """Add paired changes on a group where all three heads are complete."""
    cells = Counter(zip(x, y))
    for u, v in itertools.product((False, True), repeat=2):
        counts[prefix + "slot_" + str(int(u)) + str(int(v))] += cells[u, v]
    n10, n01 = cells[True, False], cells[False, True]
    discordant = n10 + n01
    m1, m2 = int(len(set(x)) == 2), int(len(set(y)) == 2)
    for u,v in itertools.product((0,1),repeat=2):
        counts[prefix + f"group_{u}{v}"] += (u,v)==(m1,m2)
    counts[prefix + "discordant_slots"] += discordant
    counts[prefix + "within_group_cancelled_slots"] += 2 * min(n10, n01)
    counts[prefix + "sum_absolute_group_net"] += abs(n10 - n01)
    counts[prefix + "groups_with_disagreement"] += discordant > 0
    counts[prefix + "equal_pass_count_disagreement_groups"] += (
        discordant > 0 and n10 == n01)


def paired_invariants(counts):
    """Reconcile within-group and pooled discordance, not label correctness."""
    for a, b in PAIRS:
        p = f"common_complete:{a}__{b}:"
        n10, n01 = counts[p + "slot_10"], counts[p + "slot_01"]
        discordant = counts[p + "discordant_slots"]
        cancelled = counts[p + "within_group_cancelled_slots"]
        group_net = counts[p + "sum_absolute_group_net"]
        assert discordant == n10 + n01 == cancelled + group_net
        assert 0 <= cancelled <= 2 * min(n10, n01)
        assert group_net >= abs(n10 - n01)
        assert sum(counts[p + f"group_{u}{v}"] for u,v in itertools.product((0, 1), repeat=2)) == counts["complete_heads:111:groups"]
        assert sum(counts[p + f"slot_{u}{v}"] for u,v in itertools.product((0, 1), repeat=2)) == counts["complete_heads:111:slots"]
        assert counts[p + "equal_pass_count_disagreement_groups"] <= counts[p + "groups_with_disagreement"]
        prefix = f"{a}__{b}:"
        known_discordant = counts[prefix + "slot_01"] + counts[prefix + "slot_10"]
        known_slots = sum(counts[prefix + f"slot_{u}{v}"] for u,v in itertools.product((0,1),repeat=2))
        assert counts[prefix+"retained_roster_slot_disagreement_min"] == known_discordant
        assert counts[prefix+"retained_roster_slot_disagreement_max"] == known_discordant + counts["slots"] - known_slots
        known_group_discordant = counts[prefix + "group_01"] + counts[prefix + "group_10"]
        assert known_group_discordant <= counts[prefix+"retained_roster_mixed_disagreement_min"] <= counts[prefix+"retained_roster_mixed_disagreement_max"] <= counts["groups"]

def add(counts, labels):
    n = len(labels[HEADS[0]])
    counts["groups"] += 1
    counts["slots"] += n
    for head, values in labels.items():
        prefix = head + ":"
        counts[prefix + "pass"] += values.count(True)
        counts[prefix + "fail"] += values.count(False)
        counts[prefix + "unknown"] += values.count(None)
        counts[prefix + "any_known"] += any(v is not None for v in values)
        counts[prefix + "any_pass"] += True in values
        counts[prefix + "complete"] += None not in values
        counts[prefix + "all_unknown"] += all(v is None for v in values)
        lo, hi = bounds(values)
        counts[prefix + "mixed_min"] += lo
        counts[prefix + "mixed_max"] += hi
    complete_flags = tuple(None not in labels[h] for h in HEADS)
    coverage_key = "complete_heads:" + "".join(str(int(flag)) for flag in complete_flags)
    counts[coverage_key + ":groups"] += 1
    counts[coverage_key + ":slots"] += n
    if all(complete_flags):
        for h, values in labels.items():
            counts[h + ":common_complete_pass"] += values.count(True)
            counts[h + ":common_complete_any_pass"] += True in values
            counts[h + ":common_complete_mixed"] += len(set(values)) == 2
    common_slots = [values for values in zip(*(labels[h] for h in HEADS))
                    if None not in values]
    counts["common_known_slots"] += len(common_slots)
    for i, h in enumerate(HEADS):
        counts[h + ":common_known_pass"] += sum(values[i] for values in common_slots)
    for a, b in PAIRS:
        prefix = a + "__" + b + ":"
        x, y = labels[a], labels[b]
        lower, upper = possible_disagreement(x, y)
        counts[prefix + "retained_roster_mixed_disagreement_min"] += lower
        counts[prefix + "retained_roster_mixed_disagreement_max"] += upper
        for u,v in zip(x,y):
            known = u is not None and v is not None
            counts[prefix + "retained_roster_slot_disagreement_min"] += known and u != v
            counts[prefix + "retained_roster_slot_disagreement_max"] += not known or u != v
        if all(complete_flags):
            add_common_pair(counts, "common_complete:" + prefix, x, y)
        for u, v in zip(x, y):
            if u is not None and v is not None:
                counts[prefix + "slot_" + str(int(u)) + str(int(v))] += 1
        if None not in x and None not in y:
            m1, m2 = int(len(set(x)) == 2), int(len(set(y)) == 2)
            counts[prefix + f"group_{m1}{m2}"] += 1
            counts[prefix + "any_disagreement"] += x != y


def load(path):
    raw = path.read_bytes()
    receipt = json.loads(path.with_suffix(".receipt.json").read_text())
    assert receipt["projected_sha256"] == hashlib.sha256(raw).hexdigest(), path
    rows = json.loads(raw)
    assert len(rows) == receipt["rows"], path
    return receipt, rows


def main(paths):
    counts = defaultdict(Counter)
    sources = []
    seen = set()
    for path in paths:
        receipt, rows = load(path)
        source = receipt["shard"]
        if source in seen:
            raise ValueError("duplicate source shard")
        seen.add(source)
        sources.append({k: receipt[k] for k in (
            "repo", "revision", "shard", "source_etag", "projected_sha256")})
        cur = counts["shard:" + source]
        for row in rows:
            n = row["generations_count"]
            assert type(n) is int and 1 <= n <= 8
            labels = {}
            for h in HEADS:
                values = row["correctness"].get(h)
                if values is None:
                    values = [None] * n
                assert type(values) is list and len(values) == n, (source, h, n)
                assert all(type(v) is bool or v is None for v in values)
                labels[h] = tuple(values)
            family = row["problem_type"] or "(unlabelled)"
            add(cur, labels)
            add(counts["family:" + family], labels)
            add(counts[f"size:{n}"], labels)
            add(counts[f"family_size:{family}:{n}"], labels)
        audit = path.parent / (path.stem + "-audit") / "summary.json"
        if audit.exists():
            existing = json.loads(audit.read_text())
            assert existing["rows"] == cur["groups"]
            assert existing["declared_slots"] == cur["slots"]
            for h, stats in existing["heads"].items():
                for prior, new in (("known_pass", "pass"), ("known_fail", "fail"),
                                   ("unknown", "unknown"), ("complete_groups", "complete"),
                                   ("mixed_min", "mixed_min"), ("mixed_max", "mixed_max")):
                    assert stats[prior] == cur[h + ":" + new], (source, h, prior)
            for pair, stats in existing["pairs"].items():
                for key, value in stats["paired_slot_contingency"].items():
                    assert value == cur[pair + ":slot_" + key]
                for key, value in stats["paired_complete_group_mixed_contingency"].items():
                    assert value == cur[pair + ":group_" + key]
                assert stats["complete_groups_any_slot_disagreement"] == cur[pair + ":any_disagreement"]
    grand = Counter()
    for key, value in counts.items():
        if key.startswith("shard:"):
            grand.update(value)
    for prefix in ("family:", "size:", "family_size:"):
        check = Counter()
        for key, value in counts.items():
            if key.startswith(prefix):
                check.update(value)
        assert check == grand, prefix
    for subset in (grand, *counts.values()):
        paired_invariants(subset)
    return {"schema_version": 1, "sources": sources, "total": grand, "strata": dict(sorted(counts.items())),
            "scope": "published retained declared slots; index alignment assumed; no original plan or human regrade"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    result = main(args.paths)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
