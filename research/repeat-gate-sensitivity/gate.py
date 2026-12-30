"""Exact arithmetic for repeated binary trial screening, not a skill test."""

import argparse
from fractions import Fraction
import json
from math import comb, prod


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")


def margin_bounds(total, target_low, comparator_high):
    """Sharp count range for A ∩ union(B_j) given only distinct-set margins."""
    integer(total, 1, 10**12, "total")
    integer(target_low, 0, total, "target_low")
    high = tuple(comparator_high)
    if not high:
        raise ValueError("at least one comparator is required")
    for count in high:
        integer(count, 0, total, "comparator_high")
    return max(0, target_low + max(high) - total), min(target_low, sum(high))


def witness(total, target_low, comparator_high, upper=False):
    """Construct a set of task indices attaining the requested endpoint.

    Task indices are synthetic; they do not identify real benchmark tasks.
    """
    high = tuple(comparator_high)
    lo, hi = margin_bounds(total, target_low, high)
    if total > 1_000_000:
        raise ValueError("explicit witness limited to one million tasks")
    a = set(range(target_low))
    if upper:
        # Fill disjoint portions of A first; once A is covered, fill
        # remaining cardinality from the rest of the universe.
        uncovered = list(range(target_low))
        groups = []
        for count in high:
            chosen = set(uncovered[:count])
            del uncovered[:count]
            remaining = count - len(chosen)
            if remaining:
                # Avoid allocating the full universe when the group is small.
                for i in range(total):
                    if i not in chosen:
                        chosen.add(i)
                        remaining -= 1
                        if not remaining:
                            break
            groups.append(chosen)
        wanted = hi
    else:
        # All comparator sets nested, covering outside A before inside.
        order = list(range(target_low, total)) + list(range(target_low))
        groups = [set(order[:count]) for count in high]
        wanted = lo
    if len(a & set.union(*groups)) != wanted:
        raise AssertionError("witness does not attain endpoint")
    return a, groups


def probability(value):
    if not isinstance(value, (int, str, Fraction)) or isinstance(value, bool):
        raise ValueError("probabilities must be exact fractions, integers or strings")
    p = Fraction(value)
    if not 0 <= p <= 1:
        raise ValueError("probability must be in [0,1]")
    return p


def binomial_lower(n, k, p):
    integer(n, 1, 1000, "trials")
    integer(k, -1, n, "cutoff")
    p = probability(p)
    return sum(
        (comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1)),
        Fraction(0),
    )


def screening(n, target_max, comparator_min, target_p, comparator_ps):
    """Conditional gate probabilities with within-model iid trials.

    Cross-model independence is used only for the independent estimate.
    Marginal-only bounds allow arbitrary dependence between model gates.
    """
    integer(n, 1, 1000, "trials")
    integer(target_max, 0, n, "target_max")
    integer(comparator_min, 0, n, "comparator_min")
    a = binomial_lower(n, target_max, target_p)
    qs = tuple(1 - binomial_lower(n, comparator_min - 1, p) for p in comparator_ps)
    if not qs:
        raise ValueError("at least one comparator is required")
    independent = a * (1 - prod(1 - q for q in qs))
    return {
        "target_low_probability": a,
        "comparator_high_probabilities": qs,
        "independent_gate_probability": independent,
        "arbitrary_cross_model_dependence_lower": max(Fraction(0), a + max(qs) - 1),
        "arbitrary_cross_model_dependence_upper": min(a, sum(qs)),
        # Fixed true probabilities, independent second batch, same predeclared gate.
        "independent_two_batch_joint_probability": independent**2,
        "independent_confirmation_given_screened": independent if independent else None,
    }


def encode(value):
    if isinstance(value, Fraction):
        return str(value)
    raise TypeError(f"cannot encode {type(value).__name__}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("margins", help="matched roster, anonymous margins only")
    m.add_argument("total", type=int)
    m.add_argument("target_low", type=int)
    m.add_argument("comparator_high", type=int, nargs="+")
    b = sub.add_parser("iid", help="assumption-based repeated-trial sensitivity")
    b.add_argument("--trials", type=int, required=True)
    b.add_argument("--target-max", type=int, required=True)
    b.add_argument("--comparator-min", type=int, required=True)
    b.add_argument("--target-p", required=True)
    b.add_argument("--comparator-p", nargs="+", required=True)
    args = parser.parse_args()
    try:
        if args.command == "margins":
            lower, upper = margin_bounds(args.total, args.target_low, args.comparator_high)
            result = {"minimum": lower, "maximum": upper, "total": args.total}
        else:
            result = screening(
                args.trials,
                args.target_max,
                args.comparator_min,
                args.target_p,
                args.comparator_p,
            )
        print(json.dumps(result, default=encode, indent=2, sort_keys=True))
    except (ValueError, ZeroDivisionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
