"""Second implementation: expand source rows into per-step SQLite records.

Verifies the published aggregate independently of audit_process.py; all tables
are in memory and no row-level material is output.
"""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


# Independently pinned source identity, not supplied by the candidate aggregate.
REVISION = "3bdcd5371ed567559a78f559c01c13a6deee7604"
SOURCES = {
    "gsm8k": (400, "fb1c59dfd1e83e1c5a48dbe598db27e4bc0b8bc524a09445f2d4b69178f61349"),
    "math": (1000, "60cb0d7a69cbec98d43cf50855b9b7e7294599c3c9a24bdd031abd18c3b6b136"),
    "olympiadbench": (1000, "e9d801c9f3c03f949adbfa08e90cb21ad85c0b9224bc5e98326f8215c218aa55"),
    "omnimath": (1000, "e8d7cf4512c82168dae2fe48b1718069a3002e7910af1d180a27ee0d9948ba47"),
}
BUCKETS = {"0", "1", "2", "3", "4", "5-9", "10+"}


def validate_aggregate(doc):
    if type(doc.get("schema_version")) is not int or doc["schema_version"] != 1 or doc.get("revision") != REVISION:
        raise ValueError("wrong aggregate schema or revision")
    if set(doc.get("splits", {})) != set(SOURCES):
        raise ValueError("aggregate must cover all four splits")
    strata = [(row["split"], row["final_answer_correct"])
              for row in doc["by_split_final_answer_label"]]
    if (any(type(flag) is not bool for _, flag in strata)
            or len(strata) != 8
            or set(strata) != {(split, flag) for split in SOURCES for flag in (False, True)}):
        raise ValueError("incomplete or duplicate final-answer strata")
    depth = [(row["split"], row["position"]) for row in doc["by_split_step_position"]]
    if len(depth) != 28 or set(depth) != {(split, pos) for split in SOURCES for pos in BUCKETS}:
        raise ValueError("incomplete or duplicate step-position strata")


def run(directory, aggregate):
    expected = json.loads(aggregate.read_bytes())
    validate_aggregate(expected)
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE traces(split TEXT, id TEXT PRIMARY KEY, problem TEXT,
                            generator TEXT, solution TEXT, final INTEGER, clean INTEGER);
        CREATE TABLE steps(split TEXT, id TEXT, step INTEGER, local INTEGER,
                           final INTEGER, clean INTEGER, PRIMARY KEY(id,step));
    """)
    for split, (size, fingerprint) in SOURCES.items():
        data = (directory / f"{split}.json").read_bytes()
        if (hashlib.sha256(data).hexdigest() != fingerprint
                or expected["splits"][split]["sha256"] != fingerprint):
            raise ValueError(f"{split}: source changed")
        rows = json.loads(data)
        if len(rows) != size:
            raise ValueError(f"{split}: wrong source rows")
        for row in rows:
            clean = int(row["label"] < 0)
            final = int(row["final_answer_correct"])
            db.execute("INSERT INTO traces VALUES(?,?,?,?,?,?,?)",
                       (split, row["id"], row["problem"], row["generator"],
                        json.dumps(row["steps"], separators=(",",":")), final, clean))
            # Explicit iteration over labels, no count formula.
            local = 1
            for i, _ in enumerate(row["steps"]):
                if i == row["label"]:
                    local = 0
                db.execute("INSERT INTO steps VALUES(?,?,?,?,?,?)",
                           (split, row["id"], i, local, final, clean))
                if local == 0:
                    local = None
    checks = 0

    def equal(actual, desired, name):
        nonlocal checks
        if actual != desired:
            raise ValueError(f"{name}: {actual!r} != {desired!r}")
        checks += 1

    def counts(where, args):
        t = db.execute(f"""
          SELECT COUNT(*),SUM(clean),SUM(final),SUM(final=1 AND clean=0),
                 SUM(final=0 AND clean=1) FROM traces {where}""", args).fetchone()
        s = db.execute(f"""
          SELECT COUNT(*),SUM(local=1),SUM(local=0),SUM(local IS NULL),
                 SUM(local IS NOT NULL AND local!=final),
                 SUM(local IS NOT NULL AND local!=clean) FROM steps {where}""", args).fetchone()
        return dict(zip(
            ("traces", "process_clean", "final_positive", "final_positive_process_error",
             "final_negative_process_clean", "steps", "local_positive", "local_negative",
             "local_unknown_suffix", "final_broadcast_known_contradictions",
             "clean_trace_broadcast_known_contradictions", "prefix_invalid_suffix_imputed"),
            (*t, *s, s[3])))

    def compare_counts(actual, desired, scope):
        for key, count in actual.items():
            equal(count, desired[key], f"{scope}:{key}")

    compare_counts(counts("", ()), expected["total"], "total")
    for row in expected["by_split_final_answer_label"]:
        compare_counts(counts("WHERE split=? AND final=?", (row["split"], row["final_answer_correct"])),
                       row, row["split"] + str(row["final_answer_correct"]))
    for split, report in expected["splits"].items():
        compare_counts(counts("WHERE split=?", (split,)), report["counts"], split)
        for grouping in ("problem", "problem,generator"):
            groups = db.execute(f"""
            SELECT COUNT(*),MIN(final)!=MAX(final),MIN(clean)!=MAX(clean),
                   COUNT(*)-COUNT(DISTINCT solution) FROM traces WHERE split=? GROUP BY {grouping}
            """, (split,)).fetchall()
            g = report["exact_problem_groups" if grouping == "problem"
                       else "exact_problem_generator_groups"]
            repeated = [x for x in groups if x[0] > 1]
            hist = {str(n):sum(x[0] == n for x in groups) for n in set(x[0] for x in groups)}
            actual = {"groups":len(groups), "size_histogram":hist,
                      "repeated_groups":len(repeated), "repeated_rows":sum(x[0] for x in repeated),
                      "mixed_final_groups":sum(x[1] for x in groups),
                      "mixed_process_groups":sum(x[2] for x in groups),
                      "mixed_status_disagreement_groups":sum(x[1] != x[2] for x in groups),
                      "identical_trace_extra_rows":sum(x[3] for x in groups)}
            for key, val in actual.items():
                equal(val, g[key], f"{split}:{grouping}:{key}")
    for row in expected["by_split_step_position"]:
        pos = row["position"]
        # The fixed bucket names are identifier-free; no interpolation of source text.
        where = "step>=10" if pos == "10+" else "step BETWEEN 5 AND 9" if pos == "5-9" else "step=?"
        args = (row["split"],) if pos in ("10+", "5-9") else (row["split"], int(pos))
        x = db.execute(f"SELECT SUM(local=1),SUM(local=0),SUM(local IS NULL) FROM steps WHERE split=? AND {where}", args).fetchone()
        for k, val in zip(("positive","negative","unknown"), x):
            equal(val or 0, row[k], f"{row['split']}:{pos}:{k}")
    cross = db.execute("SELECT COUNT(*) FROM (SELECT problem FROM traces GROUP BY problem HAVING COUNT(DISTINCT split)>1)").fetchone()[0]
    equal(cross, expected["exact_problem_text_cross_split_count"], "cross split count")
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("aggregate", type=Path)
    args = parser.parse_args()
    print("independent scalar/structure checks:", run(args.directory, args.aggregate))
