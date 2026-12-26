"""Audit projected published labels, not model correctness or original rollout plan."""
import csv
import hashlib
import itertools
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HEADS = ("math_verify_answer", "math_verify_reparsed_answer", "llama_verification")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def dump(p, value):
    p.write_text(json.dumps(value, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")


def normalized(row, head):
    n = row["generations_count"]
    if type(n) is not int or n < 1:
        raise ValueError("invalid declared generation count")
    record = row["correctness"]
    if record is None or record.get(head) is None:
        return [None]*n, "missing_array"
    values = record[head]
    if not isinstance(values,list) or len(values) != n:
        return [None]*n, f"array_length_mismatch:{len(values) if isinstance(values,list) else 'not_list'}"
    if any(type(v) is not bool and v is not None for v in values):
        return [None]*n, "nonbinary_array"
    return values, "partial" if None in values else "complete"


def mixed(values):
    return True in values and False in values


def csv_file(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def main(projection, target, repo):
    rows=json.loads(projection.read_text())
    receipt=json.loads(projection.with_suffix(".receipt.json").read_text())
    assert receipt["projected_sha256"] == digest(projection)
    assert receipt["rows"] == len(rows)
    target.mkdir(exist_ok=True)
    ns=[r["generations_count"] for r in rows]
    family=[r["problem_type"] if r["problem_type"] else "(unlabelled)" for r in rows]
    roster=target/"roster.csv"
    csv_file(roster, ("group_id","slot_id","family"),
             ((f"r{i}",str(j),family[i]) for i,n in enumerate(ns) for j in range(n)))
    labels={}
    summary={"scope":"published retained row-index generation slots only; not original generation attempts",
             "source":{k:receipt[k] for k in ("repo","revision","shard","source_etag","projected_sha256")},
             "rows":len(rows),"declared_slots":sum(ns),"size_distribution":dict(sorted(Counter(ns).items())),
             "family_counts":dict(Counter(family)),"heads":{},"pairs":{}}
    for head in HEADS:
        normalized_rows=[normalized(r,head) for r in rows]
        vals=[v for v,_ in normalized_rows]
        labels[head]=vals
        states=Counter(state for _,state in normalized_rows)
        counts=Counter(v for value in vals for v in value)
        all_mixed=sum(mixed(v) for v in vals)
        max_mixed=sum(len(v)>1 and (True in v or None in v) and (False in v or None in v) for v in vals)
        complete=[v for v in vals if None not in v]
        hdir=target/head;hdir.mkdir(exist_ok=True)
        results=hdir/"results.csv"
        csv_file(results,("group_id","slot_id","outcome"),
                 ((f"r{i}",str(j),"pass" if v is True else "fail" if v is False else "unknown")
                  for i, arr in enumerate(vals) for j,v in enumerate(arr)))
        context={"run_id":f'{receipt["repo"]}@{receipt["revision"]}:{receipt["shard"]}',
                 "metric_id":head,"metric_definition":f"stored Boolean label from {head} only",
                 "metric_kind":"final_scalar_binary","scorer_id":f"published {head} at dataset revision {receipt['revision']}; scorer runtime unverified",
                 "stage":"published_retained_generation_slots_not_original_rollouts","denominator":"planned_slots",
                 "known_value_policy":"exact aligned-length Boolean arrays only, null or mismatched array unknown; no independent regrade",
                 "roster_sha256":digest(roster)}
        meta=hdir/"metadata.json"
        dump(meta,{"schema_version":1,"context":context,"results_sha256":digest(results)})
        cmd=[sys.executable,"-m","scoregap.groups",str(roster.resolve()),str(results.resolve()),
             "--metadata",str(meta.resolve()),"--summary-only"]
        proc=subprocess.run(cmd,cwd=repo,capture_output=True,text=True,check=True)
        out=json.loads(proc.stdout)
        (hdir/"scoregap.json").write_text(proc.stdout)
        observed=out["overall"]
        assert observed["planned_slots"]==sum(ns)
        assert observed["status_counts"]["pass"]==counts[True]
        assert observed["status_counts"]["fail"]==counts[False]
        assert observed["status_counts"]["unknown"]==counts[None]
        assert observed["complete_groups"]==len(complete)
        assert observed["unconstrained_mixed_group_bounds"]=={"min":all_mixed,"max":max_mixed}
        summary["heads"][head]={"array_states":dict(states),"known_pass":counts[True],"known_fail":counts[False],
                                "unknown":counts[None],"complete_groups":len(complete),
                                "complete_mixed":sum(mixed(v) for v in complete),
                                "mixed_min":all_mixed,"mixed_max":max_mixed}
    for a,b in itertools.combinations(HEADS,2):
        paired_slots=Counter()
        paired_groups=Counter()
        any_change=0
        for x,y in zip(labels[a],labels[b]):
            for u,v in zip(x,y):
                if u is not None and v is not None:
                    paired_slots[f"{int(u)}{int(v)}"]+=1
            if None not in x and None not in y:
                paired_groups[f"{int(mixed(x))}{int(mixed(y))}"]+=1
                any_change+=x!=y
        summary["pairs"][f"{a}__{b}"]={"paired_slot_contingency":dict(sorted(paired_slots.items())),
                                      "paired_complete_group_mixed_contingency":dict(sorted(paired_groups.items())),
                                      "complete_groups_any_slot_disagreement":any_change}
    dump(target/"summary.json",summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
