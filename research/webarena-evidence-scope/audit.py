"""Aggregate released validator declarations, not model accuracy or final-state coverage."""
import argparse
import hashlib
import json
from pathlib import Path

DATA = "assets/dataset/webarena-verified.json"
HARD = "assets/dataset/subsets/webarena-verified-hard.json"
NONHARD = "assets/dataset/subsets/webarena-verified-non-hard.json"
TYPES = ("retrieve", "navigate", "mutate")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(rows):
    out = []
    seen = set()
    for row in rows:
        tid = row["task_id"]
        if tid in seen:
            raise ValueError(f"duplicate task ID {tid}")
        seen.add(tid)
        response = [v for v in row["eval"] if v["evaluator"] == "AgentResponseEvaluator"]
        network = [v for v in row["eval"] if v["evaluator"] == "NetworkEventEvaluator"]
        if len(response) != 1 or len(network) + 1 != len(row["eval"]):
            raise ValueError(f"unexpected evaluator inventory {tid}")
        expected = response[0]["expected"]
        if expected["task_type"] not in TYPES:
            raise ValueError("unknown operation")
        positive = [v for v in network if not v.get("should_not_exist", False)]
        negative = [v for v in network if v.get("should_not_exist", False)]
        mutation = [v for v in positive if v["expected"].get("http_method", "GET").upper()
                    in {"POST", "PUT", "PATCH", "DELETE"}]
        out.append({
            "id": tid, "kind": expected["task_type"], "success": expected["status"] == "SUCCESS",
            "network": len(network), "positive": len(positive), "negative": len(negative),
            "method_write": len(mutation),
            "positive_content": sum(bool(v["expected"].get("response_content") or
                                         v["expected"].get("response_cookies")) for v in positive),
            "explicit_status": sum("response_status" in v["expected"] for v in network),
            "default_status": sum("response_status" not in v["expected"] for v in network),
            "effective_http_200": sum(v["expected"].get("response_status", 200) == 200 for v in network),
            "any_event": sum(not v.get("last_event_only", True) for v in network),
        })
    return out


def cell(rows):
    metrics = ("network", "positive", "negative", "method_write", "positive_content",
               "explicit_status", "default_status", "effective_http_200", "any_event")
    return {
        "tasks": len(rows),
        "response_only": sum(r["network"] == 0 for r in rows),
        "tasks_any_network": sum(r["network"] > 0 for r in rows),
        "tasks_positive_network": sum(r["positive"] > 0 for r in rows),
        "tasks_negative_network": sum(r["negative"] > 0 for r in rows),
        "tasks_positive_write_method": sum(r["method_write"] > 0 for r in rows),
        "tasks_positive_content_or_cookies": sum(r["positive_content"] > 0 for r in rows),
        **{f"rules_{m}": sum(r[m] for r in rows) for m in metrics},
    }


def analyze(root):
    rows = inventory(json.loads((root / DATA).read_text()))
    hard = json.loads((root / HARD).read_text())["task_ids"]
    nonhard = json.loads((root / NONHARD).read_text())["task_ids"]
    if len(hard) != len(set(hard)) or len(nonhard) != len(set(nonhard)):
        raise ValueError("duplicate subset ID")
    if set(hard) & set(nonhard) or set(hard) | set(nonhard) != {r["id"] for r in rows}:
        raise ValueError("subsets do not partition full roster")
    scopes = {"all": rows, "hard": [r for r in rows if r["id"] in set(hard)],
              "nonhard": [r for r in rows if r["id"] in set(nonhard)]}
    return {
        "source_sha256": {name: digest(root / name) for name in (DATA, HARD, NONHARD)},
        "scopes": {s: {
            f"{kind}/{status}": cell([r for r in rs if (kind == "all" or r["kind"] == kind)
                              and (status == "all" or r["success"] == (status == "success"))])
            for kind in ("all", *TYPES) for status in ("all", "success", "non_success")
        } for s,rs in scopes.items()},
    }


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("upstream", type=Path)
    args=p.parse_args()
    print(json.dumps(analyze(args.upstream), indent=2, sort_keys=True))
