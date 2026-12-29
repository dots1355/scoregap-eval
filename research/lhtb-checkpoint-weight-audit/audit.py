"""Read-only aggregate audit of LHTB's public checkpoint reward metadata."""

import argparse
from collections import Counter
from fractions import Fraction as F
from hashlib import sha1, sha256
import json
from pathlib import Path
import re

REVISION = "fc825edbd5822b13644ab894222e42db3986ab4a"
THRESHOLDS = (F(1, 100), F(5, 100), F(95, 100), F(1))
MANIFEST_SHA = "b786fa06bf07435da6ad19d041e0bd5f43baacfc709ffb704c4d5d24f4d59802"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact_json(raw):
    def unique(items):
        d = {}
        for k, v in items:
            require(k not in d, "Duplicate JSON key")
            d[k] = v
        return d

    return json.loads(raw, parse_float=F, object_pairs_hook=unique)


def scalar(x):
    require(type(x) is int or isinstance(x, F), "Expected rational number")
    return F(x)


def reward(x):
    q = scalar(x)
    require(0 <= q <= 1, "Reward outside [0,1]")
    return q


def decimal(x):
    return f"{float(x):.8f}"


def aggregate(groups):
    """One nonempty reward-event list per distinct task, on a matched cohort."""
    groups = [x for x in groups if x]
    if not groups:
        return {"tasks": 0, "events": 0}
    sizes = [len(x) for x in groups]
    means = [sum(x, F(0)) / len(x) for x in groups]
    n, k = len(groups), sum(sizes)
    equal = sum(means, F(0)) / n
    pooled = sum((sum(x, F(0)) for x in groups), F(0)) / k
    covariance = sum(((F(s) - F(k, n)) * (v - equal) for s, v in zip(sizes, means)), F(0)) / n
    require(pooled - equal == covariance / F(k, n), "Weight-covariance identity mismatch")
    return {
        "tasks": n,
        "events": k,
        "equal_task_mean": decimal(equal),
        "event_pooled_mean": decimal(pooled),
        "pooled_minus_equal": decimal(pooled - equal),
        "max_task_events": max(sizes),
        "max_task_event_share": decimal(F(max(sizes), k)),
        "equal_task_share": decimal(F(1, n)),
        "weight_concentration_equivalent_tasks": decimal(F(k * k, sum(s * s for s in sizes))),
    }


def classify(row):
    source = row["reward_source"]
    if source == "result.json":
        return "final_result"
    if source is None and row["reward"] is None:
        return "missing_final"
    require(isinstance(source, str), "Unknown reward provenance")
    if source.startswith("disqualified"):
        return "disqualified"
    if source.startswith("policy_blocked"):
        return "policy_blocked"
    if source.startswith("last"):
        return "checkpoint_fallback"
    raise ValueError("Unknown reward provenance")


def read_source(root, source):
    path = root / ("scores" if source["name"].endswith(".json") else "") / source["name"]
    raw = path.read_bytes()
    require(len(raw) == source["bytes"], "Source length mismatch")
    require(sha256(raw).hexdigest() == source["sha256"], "Source SHA-256 mismatch")
    require(
        sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == source["git_blob"],
        "Source Git blob mismatch",
    )
    return raw


def audit_run(rows):
    ids = [r["task"] for r in rows]
    require(len(ids) == len(set(ids)) == 77, "Unexpected 77-task roster")
    reconstruction = [x for x in ids if re.search(r"__\d+$", x)]
    require(len(reconstruction) == 30, "Unexpected reconstruction count")
    counters = Counter()
    buckets = [[] for _ in range(6)]
    all_groups = []
    finals, peaks = [], []
    for row in rows:
        if row["task"] in reconstruction:
            counters["reconstruction_excluded"] += 1
            continue
        status = classify(row)
        counters[status] += 1
        if status != "final_result":
            continue
        final = reward(row["reward"])
        duration = scalar(row["minutes"])
        require(duration >= 0, "Negative duration")
        groups = [[] for _ in range(6)]
        for cp in row["checkpoints"]:
            if cp["minutes"] is None or cp["reward"] is None:
                counters["null_events_excluded"] += 1
                continue
            t, v = scalar(cp["minutes"]), reward(cp["reward"])
            if t < 0 or t > duration:
                counters["outside_recorded_duration_excluded"] += 1
                continue
            if t > 180:
                counters["beyond_180_excluded"] += 1
                continue
            groups[min(int(t // 30), 5)].append(v)
        values = [v for group in groups for v in group]
        if not values:
            counters["without_eligible_checkpoint"] += 1
            continue
        for i, group in enumerate(groups):
            if group:
                buckets[i].append(group)
        all_groups.append(values)
        finals.append(final)
        peaks.append(max([final, *values]))
    n = len(finals)
    require(n == len(all_groups) and n > 0, "Empty study cohort")
    peak_gaps = [p - f for p, f in zip(peaks, finals)]
    return {
        "cohort_counts": dict(sorted(counters.items())),
        "all_checkpoint_events": aggregate(all_groups),
        "time_bins": [aggregate(x) for x in buckets],
        "peak_vs_final": {
            "paired_tasks": n,
            "final_mean": decimal(sum(finals) / n),
            "retrospective_peak_mean": decimal(sum(peaks) / n),
            "mean_peak_gap": decimal(sum(peak_gaps) / n),
            "gap_gt_0.01": sum(g > THRESHOLDS[0] for g in peak_gaps),
            "gap_gt_0.05": sum(g > THRESHOLDS[1] for g in peak_gaps),
            "final_ge_0.95": sum(f >= THRESHOLDS[2] for f in finals),
            "peak_ge_0.95": sum(p >= THRESHOLDS[2] for p in peaks),
            "final_eq_1": sum(f == THRESHOLDS[3] for f in finals),
            "peak_eq_1": sum(p == THRESHOLDS[3] for p in peaks),
        },
    }


def study(root, manifest):
    raw = manifest.read_bytes()
    require(sha256(raw).hexdigest() == MANIFEST_SHA, "Wrong source manifest")
    sources = exact_json(raw)
    require(len(sources) == 16, "Expected 15 score files plus README")
    result, roster = [], None
    for source in sources:
        raw = read_source(root, source)
        if source["name"] == "hf-readme.md":
            continue
        rows = exact_json(raw)["tasks"]
        ids = {r["task"] for r in rows}
        require(roster is None or ids == roster, "Model-task roster differs")
        roster = ids
        result.append({"configuration": source["name"].removesuffix(".json"), **audit_run(rows)})
    require(len(result) == 15, "Submission coverage mismatch")
    return {
        "schema": "lhtb-checkpoint-weight-audit.v1",
        "hf_revision": REVISION,
        "source_manifest_sha256": MANIFEST_SHA,
        "scope": "15 paper 3h configurations, 47 released-workflow tasks; result.json final only; 0<=checkpoint time<=min(recorded duration,180)",
        "time_bin_definition": "[0,30), [30,60), [60,90), [90,120), [120,150), [150,180]",
        "runs": result,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source_directory", type=Path)
    p.add_argument(
        "--manifest", type=Path, default=Path(__file__).with_name("source-manifest.json")
    )
    args = p.parse_args()
    print(json.dumps(study(args.source_directory, args.manifest), indent=2, sort_keys=True))
