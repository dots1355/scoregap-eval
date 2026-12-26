"""Independent direct check of aggregate report from the same projected JSON bytes.

No import of aggregation or Scoregap logic. Verifies arithmetic, not source truth.
"""
import argparse
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

HEADS=("math_verify_answer","math_verify_reparsed_answer","llama_verification")
PAIRS=tuple(itertools.combinations(HEADS,2))


def direct(paths):
    totals=Counter()
    for path in paths:
        receipt=json.loads(path.with_suffix(".receipt.json").read_text())
        raw=path.read_bytes()
        assert receipt["projected_sha256"]==hashlib.sha256(raw).hexdigest()
        rows=json.loads(raw)
        for row in rows:
            n=row["generations_count"]
            labels={h:row["correctness"][h] for h in HEADS}
            for h,seq in labels.items():
                if seq is None:
                    seq=labels[h]=[None]*n
                assert len(seq)==n and all(type(x) is bool or x is None for x in seq)
                yes, no, miss=seq.count(True),seq.count(False),seq.count(None)
                totals[h+":pass"]+=yes
                totals[h+":fail"]+=no
                totals[h+":unknown"]+=miss
                totals[h+":mixed_min"]+=yes>0 and no>0
                totals[h+":mixed_max"]+=n>=2 and yes+miss>0 and no+miss>0
            totals["groups"]+=1
            totals["slots"]+=n
            complete=all(None not in seq for seq in labels.values())
            if complete:
                totals["complete_heads:111:groups"]+=1
                totals["complete_heads:111:slots"]+=n
            for a,b in PAIRS:
                x,y=labels[a],labels[b]
                pre=a+"__"+b+":"
                joint=[(u,v) for u,v in zip(x,y) if u is not None and v is not None]
                totals[pre+"retained_roster_slot_disagreement_min"]+=sum(u!=v for u,v in joint)
                totals[pre+"retained_roster_slot_disagreement_max"]+=n-sum(u==v for u,v in joint)
                # Status can be forced homogeneous, forced mixed, or flexible.
                def states(seq):
                    if len(seq)==1:
                        return {0}
                    if seq.count(True) and seq.count(False):
                        return {1}
                    if None in seq:
                        return {0,1}
                    return {0}
                sx,sy=states(x),states(y)
                totals[pre+"retained_roster_mixed_disagreement_min"]+=not bool(sx & sy)
                totals[pre+"retained_roster_mixed_disagreement_max"]+=len(sx | sy)>1
                if not complete:
                    continue
                p="common_complete:"+pre
                d=sum(u!=v for u,v in joint)
                delta=sum(x)-sum(y)
                totals[p+"discordant_slots"]+=d
                totals[p+"sum_absolute_group_net"]+=abs(delta)
                totals[p+"within_group_cancelled_slots"]+=d-abs(delta)
                totals[p+"equal_pass_count_disagreement_groups"]+=d>0 and delta==0
                for i,j in joint:
                    totals[p+"slot_"+str(int(i))+str(int(j))]+=1
                mixed_x=len(set(x))==2
                mixed_y=len(set(y))==2
                totals[p+"group_"+str(int(mixed_x))+str(int(mixed_y))]+=1
    return totals


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aggregate",type=Path)
    parser.add_argument("paths",nargs="+",type=Path)
    args=parser.parse_args()
    audit=json.loads(args.aggregate.read_text())
    expected=audit["total"]
    keys=("repo","revision","shard","source_etag","projected_sha256")
    supplied=[]
    for path in args.paths:
        r=json.loads(path.with_suffix(".receipt.json").read_text())
        supplied.append(tuple(r[k] for k in keys))
    if len(supplied)!=len(set(supplied)):
        raise ValueError("duplicate input projection")
    if set(supplied)!={tuple(r[k] for k in keys) for r in audit["sources"]}:
        raise ValueError("independent verification source set differs")
    got=direct(args.paths)
    for k,v in got.items():
        assert expected.get(k,0)==v,(k,expected.get(k,0),v)
    print(f"Independent arithmetic matched {len(got)} counters across {got['groups']} groups and {got['slots']} slots")
