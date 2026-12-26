"""Run a small bounded batch of independent projected shard audits.

Existing verified files are reused; failures are logged and not silently retried.
Use this script in successive batches instead of downloading the text columns.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run(shard, scoregap):
    projection = Path(f"shard{shard}.json")
    receipt = projection.with_suffix(".receipt.json")
    logfile = Path(f"shard{shard}-batch.log")
    with logfile.open("a", encoding="utf-8") as log:
        if projection.exists() and receipt.exists():
            saved = json.loads(receipt.read_text())
            if saved["projected_sha256"] != hashlib.sha256(projection.read_bytes()).hexdigest():
                raise ValueError(f"existing projection hash mismatch for {shard}")
        elif projection.exists() or receipt.exists():
            raise ValueError(f"partial prior receipt for {shard}; inspect")
        else:
            subprocess.run([sys.executable, "project_shard.py", str(shard), str(projection)],
                           check=True, stdout=log, stderr=subprocess.STDOUT, timeout=420)
        subprocess.run([sys.executable, "audit_labels.py", str(projection),
                        str(Path(f"shard{shard}-audit")), str(scoregap)],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    return shard


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shards", type=int, nargs="+")
    parser.add_argument("--scoregap", type=Path, default=Path("../scoregap-v04-main-verify"))
    args = parser.parse_args()
    if len(set(args.shards)) != len(args.shards) or not all(0 <= s < 39 for s in args.shards):
        parser.error("expected unique shard IDs in 0..38")
    errors = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(run, shard, args.scoregap): shard for shard in args.shards}
        for future, shard in futures.items():
            try:
                print("completed", future.result(), flush=True)
            except Exception as e:
                print("failed", shard, type(e).__name__, str(e), flush=True)
                errors.append(shard)
    if errors:
        sys.exit(1)
