"""Audit mixed binary reward groups from one fixed planned-slot manifest."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .group_bounds import GroupCounts, mixed_group_bounds
from .inputs import records


OUTCOMES = ("pass", "fail", "unknown", "error", "invalid", "not_run",
            "excluded", "required_scorer_missing")
CONTEXT_FIELDS = {"run_id", "metric_id", "metric_definition", "scorer_id",
                  "stage", "known_value_policy", "roster_sha256",
                  "metric_kind", "denominator"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _object(value, fields, label):
    if not isinstance(value, dict) or value.keys() != fields:
        raise ValueError(f"{label}: expected exactly {', '.join(sorted(fields))}")
    return value


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)


def _context(value, roster_hash):
    value = _object(value, CONTEXT_FIELDS, "context")
    for key, item in value.items():
        if not isinstance(item, str) or not item or item != item.strip():
            raise ValueError(f"context: {key} must be a nonempty trimmed string")
    if value["metric_kind"] != "final_scalar_binary":
        raise ValueError("context: metric_kind must be final_scalar_binary")
    if value["denominator"] != "planned_slots":
        raise ValueError("context: denominator must be planned_slots")
    if value["roster_sha256"] != roster_hash:
        raise ValueError("context: roster SHA-256 does not match input")
    return value


def _version(doc):
    if type(doc["schema_version"]) is not int or doc["schema_version"] != 1:
        raise ValueError("expected schema_version 1")


def load_metadata(path, hashes):
    doc = _object(_json(path), {"schema_version", "context", "results_sha256"}, "metadata")
    _version(doc)
    if doc["results_sha256"] != hashes["results"]:
        raise ValueError("metadata: results SHA-256 does not match input")
    return _context(doc["context"], hashes["roster"])


def load_exact_total(path, context, planned_slots):
    doc = _object(_json(path), {"schema_version", "context", "planned_slots",
                               "total_passes"}, "exact-total receipt")
    _version(doc)
    declared = _context(doc["context"], context["roster_sha256"])
    for key in sorted(CONTEXT_FIELDS):
        if declared[key] != context[key]:
            raise ValueError(f"exact-total receipt: context {key} differs")
    if type(doc["planned_slots"]) is not int or doc["planned_slots"] != planned_slots:
        raise ValueError("exact-total receipt: planned slot count differs")
    if type(doc["total_passes"]) is not int or not 0 <= doc["total_passes"] <= planned_slots:
        raise ValueError("exact-total receipt: expected an integer pass count")
    return doc["total_passes"]


def load_slots(roster, results):
    """Return group -> (family, slot statuses). Missing rows are not failures."""
    groups = {}
    for line, (group, slot, family) in records(roster, ("group_id", "slot_id", "family"), require_trimmed=True):
        old_family, slots = groups.setdefault(group, (family, {}))
        if old_family != family:
            raise ValueError(f"roster:{line}: inconsistent family for group {group!r}")
        if slot in slots:
            raise ValueError(f"roster:{line}: duplicate group-slot {group!r}, {slot!r}")
        slots[slot] = "absent"
    if not groups:
        raise ValueError("roster: expected at least one planned slot")
    for line, group, slot, outcome in result_rows(groups, results):
        slots = groups[group][1]
        if slots[slot] != "absent":
            raise ValueError(f"results:{line}: duplicate group-slot {group!r}, {slot!r}")
        slots[slot] = outcome
    return groups


def result_rows(groups, results):
    """Validate result row shape, roster membership and explicit statuses.

    Callers detect duplicates while assigning outcomes; absent is never an
    explicit result row.
    """
    for line, (group, slot, outcome) in records(
            results, ("group_id", "slot_id", "outcome"), require_trimmed=True):
        if group not in groups or slot not in groups[group][1]:
            raise ValueError(f"results:{line}: off-roster group-slot {group!r}, {slot!r}")
        if outcome not in OUTCOMES:
            raise ValueError(f"results:{line}: unsupported outcome {outcome!r}; use declared binary statuses")
        yield line, group, slot, outcome


def _bounds(pair):
    return dict(zip(("min", "max"), pair))


def _summary(members):
    """Members are (GroupCounts, status Counter) pairs."""
    groups = [counts for counts, _ in members]
    statuses = Counter()
    for _, counts in members:
        statuses.update(counts)
    return {
        "planned_groups": len(groups),
        "planned_slots": sum(g.slots for g in groups),
        "status_counts": {status: statuses[status] for status in (*OUTCOMES, "absent")},
        "known_slots": sum(g.passed + g.failed for g in groups),
        "unknown_slots": sum(g.unknown for g in groups),
        "complete_groups": sum(g.unknown == 0 for g in groups),
        "singleton_groups": sum(g.slots == 1 for g in groups),
        "observed_mixed_groups": sum(g.mixed_bounds[0] for g in groups),
        "unconstrained_mixed_group_bounds": _bounds(mixed_group_bounds(groups)),
    }


def group_report(groups, total_passes=None, *, include_groups=True):
    members = []
    families = defaultdict(list)
    rows = []
    for group, (family, slots) in sorted(groups.items()):
        statuses = Counter(slots.values())
        counts = GroupCounts(len(slots), statuses["pass"], statuses["fail"])
        member = (counts, statuses)
        members.append(member)
        families[family].append(member)
        if include_groups:
            rows.append({"group_id": group, "family": family, **_summary([member])})
    overall = _summary(members)
    overall["conditional_on_exact_total"] = None
    if total_passes is not None:
        overall["conditional_on_exact_total"] = {
            "total_passes": total_passes,
            "mixed_group_bounds": _bounds(mixed_group_bounds(
                [counts for counts, _ in members], total_passes)),
        }
    return {"overall": overall,
            "families_unconstrained": [{"family": name, **_summary(items)}
                                       for name, items in sorted(families.items())],
            "groups_unconstrained": rows if include_groups else None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("--metadata", type=Path, required=True,
                        help="declared scoring context and input hashes (JSON)")
    parser.add_argument("--exact-total", type=Path,
                        help="optional trusted exact pass-count receipt (JSON)")
    parser.add_argument("--summary-only", action="store_true",
                        help="omit per-group details; retain overall and family counts")
    args = parser.parse_args(argv)
    try:
        paths = {"roster": args.roster, "results": args.results, "metadata": args.metadata}
        if args.exact_total is not None:
            paths["exact_total"] = args.exact_total
        with TemporaryDirectory(prefix="scoregap-") as directory:
            frozen, hashes = {}, {}
            for name, path in paths.items():
                data = path.read_bytes()
                hashes[name] = hashlib.sha256(data).hexdigest()
                frozen[name] = Path(directory) / name
                frozen[name].write_bytes(data)
            context = load_metadata(frozen["metadata"], hashes)
            groups = load_slots(frozen["roster"], frozen["results"])
            slots = sum(len(values) for _, values in groups.values())
            total = (load_exact_total(frozen["exact_total"], context, slots)
                     if args.exact_total is not None else None)
            report = group_report(groups, total, include_groups=not args.summary_only)
        print(json.dumps({
            "schema_version": 1,
            "scope": "planned_binary_slots",
            "context": context,
            "sha256": hashes,
            "assumptions": [
                "Caller declares the same binary metric, run, scorer and stage for all slots.",
                "Each unknown slot hypothetically completes to pass or fail; not a confidence interval.",
                "Context and hashes establish consistency, not source authenticity or reward correctness.",
                "An exact total constrains only overall bounds; family and group bounds remain unconditional.",
                "Mixed rewards are not proof of same-start equivalence or learning.",
            ],
            **report,
        }, indent=2, ensure_ascii=False))
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        print(f"scoregap.groups: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
