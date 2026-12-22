"""Fetch public input metadata and run a local MiniMax coverage check.

The roster is the official test split, cross-checked against a complete export
at the pinned GitHub commit. Only task IDs and binary flags are written.
"""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import urlopen

PIN = "40f164d5b8f1d249bf95a6df8b74b577fd8e519d"
BASE = f"https://raw.githubusercontent.com/SWE-bench/experiments/{PIN}/evaluation/multilingual/"
MINIMAX = BASE + "20260216_mini-v2.0.0a0_minimax-2-5/per_instance_details.json"
COMPLETE = BASE + "20260213_mini-v2.0.0a0_gemini-3-pro/per_instance_details.json"


def fetch(url):
    with urlopen(url, timeout=20) as source:
        return json.load(source)


def roster_page(offset):
    query = urlencode({"dataset": "SWE-bench/SWE-bench_Multilingual", "config": "default",
                       "split": "test", "offset": offset, "length": 100})
    data = fetch("https://datasets-server.huggingface.co/rows?" + query)
    return [record["row"]["instance_id"] for record in data["rows"]]


def dump(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)


def main():
    from scoregap.audit import main as audit
    with ThreadPoolExecutor(5) as workers:
        roster_request = [workers.submit(roster_page, n) for n in (0, 100, 200)]
        parallel = workers.submit(fetch, COMPLETE)
        source = workers.submit(fetch, MINIMAX)
        ids = [key for job in roster_request for key in job.result()]
        if len(ids) != 300 or len(set(ids)) != 300 or set(ids) != set(parallel.result()):
            raise ValueError("official roster does not match the pinned comparison export")
        mini = source.result()
    if any(type(row.get("resolved")) is not bool for row in mini.values()):
        raise ValueError("invalid resolved flag")
    with TemporaryDirectory() as temp:
        work = Path(temp)
        roster, result = work / "roster.csv", work / "results.csv"
        dump(roster, [("task_id",), *((key,) for key in sorted(ids))])
        dump(result, [("run", "task_id", "outcome"), *(
            ("MiniMax M2.5", key, "pass" if row["resolved"] else "fail")
            for key, row in sorted(mini.items())
        )])
        return audit([str(roster), str(result)])


if __name__ == "__main__":
    sys.exit(main())
