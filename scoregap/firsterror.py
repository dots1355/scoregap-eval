"""Sharp paired first-error accuracy bounds on a frozen ordered step roster.

An unknown label may be -1, 0, or 1; a declared failed judgment scores zero.
The reference completion is shared by both judges. Bounds are conditional on
these assumptions, not confidence intervals or claims about latent truth.
"""
from collections import Counter
from itertools import product

METRICS = (
    "a_matches", "b_matches", "b_minus_a", "accuracy_disagreements",
    "a_only_correct", "b_only_correct", "both_correct", "neither_correct",
)
STATUSES = ("observed", "unresolved", "absent", "failed")


def first_positions(labels):
    """Possible first -1 ordinals (0-based); None means no error at any step.

    The complete sequence is validated, including labels after the first -1.
    A neutral (0) is distinct from unknown (None). This function does not
    impose an error-propagation rule: later labels do not change first error.
    """
    labels = tuple(labels)
    if not labels:
        raise ValueError("empty step roster")
    if any(x is not None and (type(x) is not int or x not in (-1, 0, 1))
           for x in labels):
        raise ValueError("expected -1, 0, 1 or null labels")
    possible = set()
    for ordinal, label in enumerate(labels):
        if label is None:
            possible.add(ordinal)
        elif label == -1:
            possible.add(ordinal)
            return frozenset(possible)
    possible.add(None)
    return frozenset(possible)


def _judgment(labels, status):
    if status not in STATUSES:
        raise ValueError("invalid judgment status")
    positions = first_positions(labels)
    if status in ("unresolved", "absent") and any(x is not None for x in labels):
        raise ValueError("unresolved or absent judgment must not contain known labels")
    # Empty candidate set means fixed operational no-credit, not no-error.
    return frozenset() if status == "failed" else positions


def _accuracy_options(candidates, truth):
    if truth not in candidates:
        return (0,)
    if len(candidates) == 1:
        return (1,)
    return (0, 1)


def _contrasts(a, b):
    return (a, b, b - a, int(a != b), int(a > b), int(b > a),
            int(a == b == 1), int(a == b == 0))


def _paired_outcomes(ref, a, b):
    """A single, shared latent reference is chosen before either match."""
    return {(x, y) for truth in ref for x, y in product(
        _accuracy_options(a, truth), _accuracy_options(b, truth))}


def trajectory_bounds(reference, a, b, *, status_a="observed", status_b="observed"):
    """Sharp marginal integer endpoints for one aligned trajectory.

    In the unresolved case, labels are free completions; failed judges are
    assigned no credit regardless of latent labels, on this fixed roster.
    Returned endpoints need not describe all attainable values between them.
    """
    reference, a, b = tuple(reference), tuple(a), tuple(b)
    if not len(reference) == len(a) == len(b):
        raise ValueError("reference and judges must share the same step roster")
    r = first_positions(reference)
    p = _judgment(a, status_a)
    q = _judgment(b, status_b)
    outcomes = _paired_outcomes(r, p, q)
    measures = zip(*(_contrasts(x, y) for x, y in outcomes))
    return {name: {"min": min(values), "max": max(values)}
            for name, values in zip(METRICS, measures)}


class FirstErrorAudit:
    """Streaming aggregate; caller must align and deduplicate trajectories."""

    def __init__(self):
        self.trajectories = 0
        self.steps = 0
        self.statuses = Counter()
        self.coverage = Counter()
        self.lower = dict.fromkeys(METRICS, 0)
        self.upper = dict.fromkeys(METRICS, 0)
        self.separate_lower = self.separate_upper = 0
        self.strictly_tighter = 0

    def add(self, reference, a, b, *, status_a="observed", status_b="observed"):
        reference, a, b = tuple(reference), tuple(a), tuple(b)
        bounds = trajectory_bounds(reference, a, b, status_a=status_a, status_b=status_b)
        self.trajectories += 1
        self.steps += len(reference)
        self.statuses[status_a, status_b] += 1
        for name, labels, status in (("reference", reference, "observed"),
                                     ("a", a, status_a), ("b", b, status_b)):
            self.coverage[name, "known_labels"] += sum(v is not None for v in labels)
            self.coverage[name, "unknown_labels"] += sum(v is None for v in labels)
            if status != "failed":
                self.coverage[name, "determined_first_error_trajectories"] += int(
                    len(first_positions(labels)) == 1)
            else:
                self.coverage[name, "failed_trajectories"] += 1
        for name, bound in bounds.items():
            self.lower[name] += bound["min"]
            self.upper[name] += bound["max"]
        loose_lo = bounds["b_matches"]["min"] - bounds["a_matches"]["max"]
        loose_hi = bounds["b_matches"]["max"] - bounds["a_matches"]["min"]
        self.separate_lower += loose_lo
        self.separate_upper += loose_hi
        shared = bounds["b_minus_a"]
        self.strictly_tighter += int(loose_lo < shared["min"] or loose_hi > shared["max"])

    def report(self):
        return {
            "trajectories": self.trajectories,
            "steps": self.steps,
            "status_pairs": {a: {b: self.statuses[a, b] for b in STATUSES}
                             for a in STATUSES},
            "coverage": {head: {field: self.coverage[head, field] for field in (
                "known_labels", "unknown_labels", "determined_first_error_trajectories",
                "failed_trajectories")} for head in ("reference", "a", "b")},
            "match_count_bounds": {name: {"min": self.lower[name], "max": self.upper[name]}
                                   for name in METRICS},
            "separate_marginal_b_minus_a_outer_bound": {
                "min": self.separate_lower, "max": self.separate_upper},
            "shared_reference_strictly_tighter_trajectories": self.strictly_tighter,
        }


def _object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"nonfinite JSON constant: {value}")


def _read_json(path):
    import hashlib
    import json

    data = path.read_bytes()
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_object_pairs,
                       parse_constant=_invalid_constant)
    return value, hashlib.sha256(data).hexdigest()


def _fields(value, fields, context):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(f"{context}: expected fields {', '.join(fields)}")


def _id(value, context):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{context}: expected nonempty, trimmed string")
    return value


def load_roster(path):
    """Load an independent, ordered trajectory/step manifest and its hash."""
    data, digest = _read_json(path)
    fields = ("schema", "roster_id", "label_protocol_id", "stage", "trajectories")
    _fields(data, fields, "roster")
    if data["schema"] != "scoregap.firsterror.roster.v1":
        raise ValueError("unsupported roster schema")
    context = {k: _id(data[k], k) for k in ("roster_id", "label_protocol_id", "stage")}
    context["roster_sha256"] = digest
    rows = data["trajectories"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("roster must have at least one trajectory")
    roster = {}
    for row in rows:
        _fields(row, ("id", "family", "steps"), "roster trajectory")
        key = _id(row["id"], "trajectory id")
        if key in roster:
            raise ValueError(f"duplicate trajectory id: {key!r}")
        steps = row["steps"]
        if not isinstance(steps, list) or not steps:
            raise ValueError(f"trajectory {key!r}: empty or invalid ordered steps")
        steps = tuple(_id(s, "step id") for s in steps)
        if len(set(steps)) != len(steps):
            raise ValueError(f"trajectory {key!r}: duplicate step id")
        roster[key] = (_id(row["family"], "family"), steps)
    return roster, context


def load_labels(path, roster, context, *, reference=False):
    """Reject off-roster IDs, conflicting context and noncanonical labels."""
    data, digest = _read_json(path)
    fields = ("schema", "roster_sha256", "label_protocol_id", "stage",
              "source_id", "trajectories")
    _fields(data, fields, "labels")
    if data["schema"] != "scoregap.firsterror.labels.v1":
        raise ValueError("unsupported labels schema")
    for key in ("roster_sha256", "label_protocol_id", "stage"):
        if data[key] != context[key]:
            raise ValueError(f"labels context differs: {key}")
    source_id = _id(data["source_id"], "source_id")
    if not isinstance(data["trajectories"], dict):
        raise ValueError("labels trajectories must be an object")
    records = {}
    allowed = ("observed", "unresolved") if reference else ("observed", "unresolved", "failed")
    for key, row in data["trajectories"].items():
        if key not in roster:
            raise ValueError(f"off-roster trajectory id: {key!r}")
        _fields(row, ("status", "steps"), f"labels trajectory {key!r}")
        status, steps = row["status"], row["steps"]
        if status not in allowed:
            raise ValueError(f"invalid trajectory status: {status!r}")
        if not isinstance(steps, dict) or not steps.keys() <= set(roster[key][1]):
            raise ValueError(f"trajectory {key!r}: invalid or off-roster step IDs")
        labels = tuple(steps.get(s) for s in roster[key][1])
        _judgment(labels, status)
        records[key] = status, labels
    return records, {"source_id": source_id, "sha256": digest}


def audit_files(roster_path, ref_path, a_path, b_path, *, by_family=False):
    roster, context = load_roster(roster_path)
    ref, ref_receipt = load_labels(ref_path, roster, context, reference=True)
    a, a_receipt = load_labels(a_path, roster, context)
    b, b_receipt = load_labels(b_path, roster, context)
    if len({r["source_id"] for r in (ref_receipt, a_receipt, b_receipt)}) != 3:
        raise ValueError("reference, A and B must have distinct source IDs")
    overall = FirstErrorAudit()
    families = {}
    ref_status = Counter()
    family_ref_status = {}
    for key, (family, steps) in roster.items():
        fallback = ("absent", (None,) * len(steps))
        rs, rl = ref.get(key, fallback)
        sa, al = a.get(key, fallback)
        sb, bl = b.get(key, fallback)
        ref_status[rs] += 1
        overall.add(rl, al, bl, status_a=sa, status_b=sb)
        if by_family:
            if family not in families:
                families[family] = FirstErrorAudit()
                family_ref_status[family] = Counter()
            families[family].add(rl, al, bl, status_a=sa, status_b=sb)
            family_ref_status[family][rs] += 1
    def result(audit, statuses):
        return {**audit.report(), "reference_status": {
            key: statuses[key] for key in ("observed", "unresolved", "absent")}}
    return {
        "schema": "scoregap.firsterror.report.v1",
        "context": context,
        "sources": {"reference": ref_receipt, "a": a_receipt, "b": b_receipt},
        "assumptions": {
            "unknown_label_completions": [-1, 0, 1],
            "failed_judgment_policy": "fixed_zero_credit",
            "reference_completion": "shared_between_judges",
            "other_completions": "unconstrained_independent",
            "denominator": "one_per_planned_trajectory",
        },
        "overall": result(overall, ref_status),
        "by_family": {k: result(v, family_ref_status[k])
                      for k, v in sorted(families.items())},
    }


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("--by-family", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = audit_files(args.roster, args.reference, args.a, args.b,
                             by_family=args.by_family)
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
