"""Read-only audit of the pinned KernelBench archived timing summaries."""

from collections import Counter
from decimal import Decimal
from fractions import Fraction
from itertools import product
from pathlib import Path
import argparse
import hashlib
import json
import subprocess

COMMIT = "423217d9fda91e0c2d67e4a43bf62f96f6d104f1"
CONTEXTS = ("H100_Modal", "H100_PCIe_LambdaLabs")
MODES = ("eager", "compile")
LEVELS = ("level1", "level2", "level3")
THRESHOLDS = ("1", "1.1", "1.5", "2")
FILES = {
    (CONTEXTS[0], MODES[0]): (
        "baseline_time_torch.json",
        "8e8f4c262ce4ad0aa074c095ba90690f89cc4d0cdb644b842e3a6bea3762bd22",
    ),
    (CONTEXTS[0], MODES[1]): (
        "baseline_time_torch_compile_inductor_default.json",
        "893d6e8836aad252a5b927350a2c196931793fd4f95157d4f8af80f211a45459",
    ),
    (CONTEXTS[1], MODES[0]): (
        "baseline_time_torch.json",
        "0da6e4a2e97916dc1cbc8fa5ee61985e85badda6b3f45f1d49fc91939130f699",
    ),
    (CONTEXTS[1], MODES[1]): (
        "baseline_time_torch_compile_inductor_default.json",
        "5973a32e2645e67580b42fde462616ad072d4236885c1f999b1114b9fb812a13",
    ),
}
HARDWARE = {CONTEXTS[0]: "NVIDIA H100 80GB HBM3", CONTEXTS[1]: "NVIDIA H100 PCIe"}


def unique_keys(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError(f"Duplicate JSON key: {k}")
        result[k] = v
    return result


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def load_sources(root):
    if git(root, "rev-parse", "HEAD").decode().strip() != COMMIT:
        raise ValueError("Unexpected source revision; check out the pinned commit")
    paths = (
        git(
            root,
            "ls-tree",
            "-r",
            "--name-only",
            COMMIT,
            "--",
            *(f"KernelBench/{level}" for level in LEVELS),
        )
        .decode()
        .splitlines()
    )
    roster = {(Path(path).parent.name, Path(path).name) for path in paths}
    if len(paths) != len(roster) or Counter(k[0] for k in roster) != dict(
        zip(LEVELS, (100, 100, 50))
    ):
        raise ValueError("Unexpected roster")
    receipts = []
    tables = {}
    for (context, mode), (name, digest) in FILES.items():
        path = f"results/timing/{context}/{name}"
        data = (root / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest or data != git(
            root, "show", f"{COMMIT}:{path}"
        ):
            raise ValueError(f"Timing file differs from pinned source: {path}")
        raw = json.loads(
            data, parse_float=Decimal, parse_int=Decimal, object_pairs_hook=unique_keys
        )
        table = {
            (level, key): value for level, values in raw.items() for key, value in values.items()
        }
        if set(raw) != set(LEVELS) or set(table) != roster:
            raise ValueError(f"Timing file differs from pinned roster: {path}")
        for key, v in table.items():
            if (
                set(v) != {"mean", "min", "max", "std", "num_trials", "hardware", "device"}
                or any(
                    type(v[field]) is not Decimal or not v[field].is_finite()
                    for field in ("mean", "min", "max", "std")
                )
                or not 0 < v["min"] <= v["mean"] <= v["max"]
                or v["std"] < 0
                or v["num_trials"] != 100
                or v["hardware"] != HARDWARE[context]
                or v["device"] != "cuda:0"
            ):
                raise ValueError(f"Invalid timing summary: {path}: {key}")
        tables[context, mode] = table
        receipts.append(
            {
                "path": path,
                "sha256": digest,
                "bytes": len(data),
                "git_blob": git(root, "rev-parse", f"{COMMIT}:{path}").decode().strip(),
                "rows": len(table),
                "reported_hardware": HARDWARE[context],
            }
        )
    return sorted(roster), tables, receipts


def mean_label(eager, compiled, threshold):
    return int(Fraction(eager["mean"]) > threshold * Fraction(compiled["mean"]))


def range_labels(eager, compiled, threshold):
    # All Cartesian combinations of the REPORTED closed ranges. Bounds are
    # not sampling confidence intervals, predictions, or paired trial counts.
    lo = Fraction(eager["min"]) / Fraction(compiled["max"])
    hi = Fraction(eager["max"]) / Fraction(compiled["min"])
    if lo > threshold:
        return (1,)
    if hi <= threshold:
        return (0,)
    return (0, 1)


def summarize(pairs):
    mean = Counter()
    ranges = Counter()
    bounds = {key: [0, 0] for key in ("both_pass", "discordant", "B_minus_A")}
    for point_a, point_b, possible_a, possible_b in pairs:
        mean[f"{point_a}{point_b}"] += 1
        ranges[f"{''.join(map(str, possible_a))}/{''.join(map(str, possible_b))}"] += 1
        if point_a not in possible_a or point_b not in possible_b:
            raise ValueError("Mean label outside reported range")
        outcomes = list(product(possible_a, possible_b))
        functions = {
            "both_pass": lambda a, b: a * b,
            "discordant": lambda a, b: int(a != b),
            "B_minus_A": lambda a, b: b - a,
        }
        for key, f in functions.items():
            values = [f(a, b) for a, b in outcomes]
            bounds[key][0] += min(values)
            bounds[key][1] += max(values)
    return {
        "n": len(pairs),
        "mean_labels": {k: mean[k] for k in ("00", "01", "10", "11")},
        "range_labels": {
            f"{a}/{b}": ranges[f"{a}/{b}"] for a, b in product(("0", "1", "01"), repeat=2)
        },
        "cartesian_count_bounds": bounds,
    }


def study(root):
    roster, tables, receipts = load_sources(root)
    reports = {}
    witnesses = {}
    for p in THRESHOLDS:
        threshold = Fraction(p)
        pairs = {}
        examples = []
        for key in roster:
            a, b = [tables[c, "eager"][key] for c in CONTEXTS]
            x, y = [tables[c, "compile"][key] for c in CONTEXTS]
            ra, rb = range_labels(a, x, threshold), range_labels(b, y, threshold)
            pa, pb = mean_label(a, x, threshold), mean_label(b, y, threshold)
            pairs[key] = (pa, pb, ra, rb)
            if (ra, rb) in (((1,), (0,)), ((0,), (1,))):
                examples.append(
                    {
                        "level": key[0],
                        "task": key[1],
                        "mean_labels": [pa, pb],
                        "range_labels": [list(ra), list(rb)],
                        "timings": {
                            f"{c}/{m}": {
                                f: str(tables[c, m][key][f]) for f in ("min", "mean", "max")
                            }
                            for c, m in FILES
                        },
                    }
                )
        reports[p] = {
            "all": summarize(list(pairs.values())),
            **{
                level: summarize([v for k, v in pairs.items() if k[0] == level]) for level in LEVELS
            },
        }
        witnesses[p] = examples
    roster_hash = hashlib.sha256(
        "".join(f"{level}/{name}\n" for level, name in roster).encode()
    ).hexdigest()
    return {
        "schema": "kernelbench-baseline-portability.v1",
        "commit": COMMIT,
        "context_A": CONTEXTS[0],
        "context_B": CONTEXTS[1],
        "roster_sha256": roster_hash,
        "sources": receipts,
        "threshold_rule": "eager_time > threshold * compile_time",
        "scope": "archived reference timing summaries; no candidate correctness, GPU rerun or historical trial pairing",
        "results": reports,
        "opposite_range_witnesses": witnesses,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(study(args.source), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
