"""Paired binary labels on one fixed group/slot roster.

The two label sets need not be correct. Unknowns complete independently; these
are identification bounds, not confidence intervals or training guarantees.
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .group_bounds import GroupCounts
from .groups import OUTCOMES, load_metadata, load_slots, result_rows


STATUSES = (*OUTCOMES, "absent")
MIXED_STATES = ("nonmixed", "mixed", "unresolved")
BINARY = {"fail": (0,), "pass": (1,), "nonmixed": (0,), "mixed": (1,)}


def _matrix(counter, states):
    return {a: {b: counter[a, b] for b in states} for a in states}


def _contrast(a, b):
    """Indicators under one joint binary completion, always B minus A."""
    return (int(a != b), int(a > b), int(b > a), b - a)


def _bounds(counter):
    metrics = ("disagreements", "a_only_positive", "b_only_positive", "b_minus_a")
    lower, upper = [0] * len(metrics), [0] * len(metrics)
    for (a, b), count in counter.items():
        possible = list(zip(*(_contrast(x, y) for x, y in product(
            BINARY.get(a, (0, 1)), BINARY.get(b, (0, 1))))))
        for i, values in enumerate(possible):
            lower[i] += min(values) * count
            upper[i] += max(values) * count
    return {name: {"min": lo, "max": hi}
            for name, lo, hi in zip(metrics, lower, upper)}


def _mixed_status(counts, size):
    lo, hi = GroupCounts(size, counts["pass"], counts["fail"]).mixed_bounds
    return "unresolved" if lo != hi else MIXED_STATES[lo]


class PairAudit:
    """Streaming aggregate; the caller must align and deduplicate group slots.

    Each add call represents one distinct nonempty group, with equally long
    slot sequences in the same order. No raw IDs or labels are retained.
    """

    def __init__(self):
        self.slots = Counter()
        self.groups = Counter()
        self.complete_groups = Counter()
        self.complete_group_slots = Counter()
        self.complete_groups_with_disagreement = 0
        self.any_disagreement_min = self.any_disagreement_max = 0
        self.within_group_offset = 0

    def add(self, a, b):
        a, b = tuple(a), tuple(b)
        if len(a) != len(b) or not a:
            raise ValueError("expected equal nonempty group slot sequences")
        if any(s not in STATUSES for s in (*a, *b)):
            raise ValueError("unsupported slot status")
        counts_a, counts_b = Counter(a), Counter(b)
        pairs = Counter(zip(a, b))
        self.slots.update(pairs)
        group = (_mixed_status(counts_a, len(a)), _mixed_status(counts_b, len(b)))
        self.groups[group] += 1

        only_a, only_b = pairs["pass", "fail"], pairs["fail", "pass"]
        known_pairs = sum(pairs[x, y] for x, y in product(("pass", "fail"), repeat=2))
        complete = known_pairs == len(a)
        disagreement = only_a + only_b
        self.any_disagreement_min += int(disagreement > 0)
        self.any_disagreement_max += int(disagreement > 0 or not complete)
        self.within_group_offset += 2 * min(only_a, only_b)
        if complete:
            self.complete_groups[group] += 1
            self.complete_group_slots.update(pairs)
            self.complete_groups_with_disagreement += int(disagreement > 0)

    def report(self):
        known = {pair: count for pair, count in self.slots.items()
                 if all(s in ("pass", "fail") for s in pair)}
        only_a = known.get(("pass", "fail"), 0)
        only_b = known.get(("fail", "pass"), 0)
        pooled_offset = 2 * min(only_a, only_b)
        return {
            "groups": sum(self.groups.values()),
            "slots": sum(self.slots.values()),
            "slot_status_pairs": _matrix(self.slots, STATUSES),
            "slot_completion_bounds": _bounds(self.slots),
            "both_known_slots": sum(known.values()),
            "both_known_slot_pairs": _matrix(Counter(known), ("fail", "pass")),
            "both_known_slot_offset": {
                "disagreements": only_a + only_b,
                "b_minus_a_passes": only_b - only_a,
                "pooled": pooled_offset,
                "within_groups": self.within_group_offset,
                "between_groups": pooled_offset - self.within_group_offset,
            },
            "mixed_status_pairs": _matrix(self.groups, MIXED_STATES),
            "mixed_status_completion_bounds": _bounds(self.groups),
            "groups_with_any_slot_disagreement_bounds": {
                "min": self.any_disagreement_min,
                "max": self.any_disagreement_max,
            },
            "both_complete_groups": sum(self.complete_groups.values()),
            "both_complete_group_mixed_pairs": _matrix(
                self.complete_groups, ("nonmixed", "mixed")),
            "both_complete_group_slot_pairs": _matrix(
                self.complete_group_slots, ("fail", "pass")),
            "both_complete_groups_with_any_slot_disagreement":
                self.complete_groups_with_disagreement,
        }


def compare_contexts(a, b):
    """Shared run/stage/roster, but separate scorer/metric identities."""
    for key in ("run_id", "stage", "roster_sha256", "denominator", "metric_kind"):
        if a[key] != b[key]:
            raise ValueError(f"metadata: context {key} differs between A and B")


def load_paired_slots(roster, a, b):
    """Store both outcomes under one roster, without duplicating identities."""
    groups = load_slots(roster, a)
    for _, slots in groups.values():
        for slot, outcome in slots.items():
            slots[slot] = (outcome, "absent")
    for line, group, slot, outcome in result_rows(groups, b):
        slots = groups[group][1]
        a_value, b_value = slots[slot]
        if b_value != "absent":
            raise ValueError(f"results B:{line}: duplicate group-slot {group!r}, {slot!r}")
        slots[slot] = (a_value, outcome)
    return groups


def _snapshot(source, destination):
    digest = hashlib.sha256()
    with source.open("rb") as reader, destination.open("wb") as writer:
        for chunk in iter(lambda: reader.read(1024 * 1024), b""):
            writer.write(chunk)
            digest.update(chunk)
    return digest.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("a", type=Path, help="label set A results CSV")
    parser.add_argument("b", type=Path, help="label set B results CSV")
    parser.add_argument("--metadata-a", type=Path, required=True)
    parser.add_argument("--metadata-b", type=Path, required=True)
    parser.add_argument("--by-family", action="store_true",
                        help="include each roster family's aggregate report")
    args = parser.parse_args(argv)
    try:
        paths = {key: getattr(args, key) for key in
                 ("roster", "a", "b", "metadata_a", "metadata_b")}
        with TemporaryDirectory(prefix="scoregap-paired-") as directory:
            frozen = {key: Path(directory) / key for key in paths}
            hashes = {key: _snapshot(path, frozen[key]) for key, path in paths.items()}
            contexts = {key: load_metadata(frozen[f"metadata_{key}"], {
                "roster": hashes["roster"], "results": hashes[key]}) for key in ("a", "b")}
            compare_contexts(contexts["a"], contexts["b"])
            groups = load_paired_slots(frozen["roster"], frozen["a"], frozen["b"])
            overall = PairAudit()
            families = {}
            for family, slots in groups.values():
                audit_a, audit_b = zip(*slots.values())
                overall.add(audit_a, audit_b)
                if args.by_family:
                    if family not in families:
                        families[family] = PairAudit()
                    families[family].add(audit_a, audit_b)
            result = {
                "schema_version": 1,
                "scope": "paired_binary_labels_on_declared_common_roster",
                "contexts": contexts,
                "sha256": hashes,
                "assumptions": [
                    "A and B refer to identical declared group/slot identities; hashes do not establish source authenticity.",
                    "Scoring definitions and known-value policies may differ; comparison is descriptive, not correctness.",
                    "All non-pass/fail slot statuses are unknown for hypothetical independent binary completions.",
                    "Bounds are sharp endpoint counts, not confidence intervals or simultaneous guarantees for all metrics.",
                    "Mixed/nonmixed refers to the whole declared group, including hypothetical unknown completions.",
                    "Both-complete groups have every slot known under both labels; an incomplete group can have determined mixed status.",
                    "Offsets use paired known slots only; they are not gradients or evidence of learning.",
                ],
                "overall": overall.report(),
                "families": ([{"family": family, **audit.report()}
                              for family, audit in sorted(families.items())]
                             if args.by_family else None),
            }
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        print(f"scoregap.paired: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
