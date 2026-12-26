"""Validate projection receipt identities and range metadata without downloading source text."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from report_audit import EXPECTED_SHARDS, REPO, REVISION

COLUMNS = ["problem_type", "generations_count", "correctness"]


def check(manifest, paths):
    assert manifest["id"] == REPO and manifest["sha"] == REVISION
    manifest_shards = {item["rfilename"] for item in manifest["siblings"]
                       if item["rfilename"].endswith(".parquet")}
    assert manifest_shards == EXPECTED_SHARDS
    found = set()
    result = []
    for path in paths:
        name = path.name
        match = re.fullmatch(r"shard(\d+)\.json",name)
        if not match:
            raise ValueError(f"expected canonical projection name, got {name}")
        expected = f"data/train-{int(match[1]):05d}-of-00039.parquet"
        r = json.loads(path.with_suffix(".receipt.json").read_text())
        assert r["repo"] == REPO and r["revision"] == REVISION
        assert r["shard"] == expected and expected in manifest_shards
        assert expected not in found
        found.add(expected)
        assert r["projected_columns"] == COLUMNS
        assert r["source_etag"] and type(r["source_bytes"]) is int and r["source_bytes"] > 0
        assert hashlib.sha256(path.read_bytes()).hexdigest() == r["projected_sha256"]
        assert len(json.loads(path.read_text())) == r["rows"]
        ranges = r["range_reads"]
        assert ranges and ranges[0]["end"] == r["source_bytes"]-1
        assert ranges[0]["start"] == max(0,r["source_bytes"]-65536)
        assert ranges[0].get("source","network")=="network"
        for interval in ranges:
            a,b,n=interval["start"],interval["end"],interval["length"]
            assert all(type(k) is int for k in (a,b,n))
            assert 0<=a<=b<r["source_bytes"] and n==b-a+1
            assert re.fullmatch(r"[0-9a-f]{64}",interval["sha256"])
            assert interval.get("source","network") in ("network","cache")
        total = sum(x["length"] for x in ranges)
        assert total<=16*1024*1024
        physical = sum(x["length"] for x in ranges if x.get("source","network")=="network")
        result.append({"shard":expected,"rows":r["rows"],"source_bytes":r["source_bytes"],
                       "range_bytes_consumed":total,"network_bytes_in_completed_attempt":physical,
                       "range_requests":len(ranges),"source_etag":r["source_etag"],
                       "projection_sha256":r["projected_sha256"]})
    return {"source_repo":REPO,"source_revision":REVISION,"validated_shards":sorted(result,key=lambda x:x["shard"]),
            "missing_shards":sorted(manifest_shards-found),
            "limit":"Receipt metadata and projection hashes validate consistency. They do not establish external proof of original generations or full-object hashes. Failed-attempt traffic is excluded."}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths",type=Path,nargs="+")
    parser.add_argument("--manifest",type=Path,default=Path("repo.json"))
    parser.add_argument("-o","--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.write_text(json.dumps(check(json.loads(args.manifest.read_text()),args.paths),indent=2,sort_keys=True)+"\n")
