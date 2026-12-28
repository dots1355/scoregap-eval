"""Independent SQLite identity census and integer-programming bounds."""

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sqlite3

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint


def verify_census(root, expected):
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "create table labels(split int, uid text primary key, gold text, instr text, recording text)"
        )
        for i, name in enumerate(("AgentHorizon.jsonl", "AgentHorizon-Simple.jsonl")):
            rows = [json.loads(line) for line in (root / name).read_text().splitlines()]
            db.executemany(
                "insert into labels values(?,?,?,?,?)",
                [
                    (i, r["trajectory_id"], r["label"], r["instruction_id"], r["steps_id"])
                    for r in rows
                ],
            )
        counts = db.execute("select split,gold,count(*) from labels group by split,gold").fetchall()
        assert {(i, gold): n for i, gold, n in counts} == {
            (i, gold): n
            for i, split in enumerate(expected["counts"])
            for gold, n in split.items()
        }
        paired = db.execute(
            """select p.split,n.split,count(*) from labels p join labels n using(recording)
                             where p.gold='positive' and n.gold='negative' group by p.split,n.split"""
        ).fetchall()
        matrix = [[0, 0], [0, 0]]
        for i, j, n in paired:
            matrix[i][j] = n
        assert matrix == expected["matched_pair_matrix"]
        assert sum(map(sum, matrix)) == expected["matched_recording_contrasts"]
        unmatched = [0, 0]
        for j, n in db.execute(
            """select n.split,count(*) from labels n
               where n.gold='negative' and not exists
               (select 1 from labels p where p.gold='positive'
                and p.recording=n.recording) group by n.split"""
        ):
            unmatched[j] = n
        assert unmatched == expected["unmatched_negative_counts"]
        for field in ("instr", "recording"):
            n = db.execute(
                f"select count(*) from (select {field} from labels group by {field} having count(distinct split)=2)"
            ).fetchone()[0]
            shared = expected["cross_split_origins"][
                {"instr": "instruction_id", "recording": "steps_id"}[field]
            ]
            assert n == shared["distinct_shared"]
            for i, side in enumerate(("A", "B")):
                nrows = db.execute(
                    f"""select count(*) from labels x where x.split=?
                        and exists(select 1 from labels y
                                   where y.split!=x.split and y.{field}=x.{field})""",
                    (i,),
                ).fetchone()[0]
                assert nrows == shared[f"rows_in_{side}"]
        # Derive family membership from the negative edge as a relational join.
        db.execute(
            """create view family as
          select l.split, min(n.instr,n.recording) a, max(n.instr,n.recording) b
          from labels l join labels n on l.recording=n.recording where n.gold='negative'"""
        )
        rows = db.execute(
            "select a,b,sum(split=0),sum(split=1) from family group by a,b"
        ).fetchall()
        assert len(rows) == expected["families"]
        assert [
            sum(a > 0 for _, _, a, _ in rows),
            sum(b > 0 for _, _, _, b in rows),
        ] == [expected["families_in_A"], expected["families_in_B"]]
        assert Counter(str(a + b) for _, _, a, b in rows) == expected["family_size_histogram"]
        assert Counter(f"{a}/{b}" for _, _, a, b in rows) == expected["family_split_histogram"]
        assert sum(a > 0 and b > 0 for _, _, a, b in rows) == expected["shared_families"]
        assert [
            sum(a for _, _, a, b in rows if a and b),
            sum(b for _, _, a, b in rows if a and b),
        ] == expected["family_rows_in_shared"]
        assert sum(a + b for _, _, a, b in rows) == sum(sum(c.values()) for c in expected["counts"])
        assert (
            db.execute("select count(distinct recording) from labels").fetchone()[0]
            == expected["distinct_recordings"]
        )


def verify_marginals(root, receipt):
    # Parse the source independently and use exact rational half-up intervals,
    # not the Decimal rounding or table parser in audit.py.
    text = (root / "docs/supplementary-results.md").read_bytes()
    assert sha256(text).hexdigest() == receipt["supplement_sha256"]
    blocks = re.findall(
        r"^## Full model-interface grid:.*?\n(.*?)(?=^## )",
        text.decode(),
        re.M | re.S,
    )
    assert len(blocks) == 2
    pattern = re.compile(
        r"^\| ([^|]+?) \| ([^|]+?) \| (\d+\.\d) \| (\d+\.\d) \| (\d+\.\d) \|",
        re.M,
    )
    tables = []
    for block in blocks:
        rows = pattern.findall(block)
        tab = {
            (m, interface): (bal, pos, neg)
            for m, interface, bal, pos, neg in rows
        }
        assert len(rows) == len(tab) == 15
        tables.append(tab)
    assert tables[0].keys() == tables[1].keys()

    def matches(actual, reported):
        # A cell p rounded to one decimal accepts p - .05 <= x < p + .05.
        return Fraction(reported) - Fraction(1, 20) <= actual < Fraction(reported) + Fraction(1, 20)

    runs = {(r["model"], r["interface"]): r for r in receipt["reported_runs"]}
    assert len(runs) == len(receipt["reported_runs"]) == 15
    assert runs.keys() == tables[0].keys()
    for key, run in runs.items():
        assert run["reported_balanced_accuracy"] == [tab[key][0] for tab in tables]
        assert run["reported_class_percentages"] == [
            x for tab in tables for x in tab[key][1:]
        ]
        for i, tab in enumerate(tables):
            balanced, pos, neg = tab[key]
            denominators = [
                receipt["paired"]["counts"][i][label]
                for label in ("positive", "negative")
            ]
            observed = run["recovered_correct_counts"][2 * i : 2 * i + 2]
            for k, n, reported in zip(observed, denominators, (pos, neg)):
                assert [v for v in range(n + 1) if matches(Fraction(100 * v, n), reported)] == [k]
            assert matches(
                sum(Fraction(50 * k, n) for k, n in zip(observed, denominators)), balanced
            )


def milp_endpoints(matrix, unmatched, pc, nc):
    # Integer variables x[i,j,a,b] = count of pairs of class i,j where
    # the positive and crossed-negative verdicts are correct (a,b).
    # Two additional variables count correct singleton negatives per subset.
    states = list(product(range(2), repeat=4))
    pcols = [np.array([int(i == k and a == 1) for i, j, a, b in states] + [0, 0]) for k in (0, 1)]
    ncols = [
        np.array([int(j == k and b == 1) for i, j, a, b in states] + [int(k == 0), int(k == 1)])
        for k in (0, 1)
    ]
    groups = [
        np.array([int(i == k and j == l) for i, j, a, b in states] + [0, 0])
        for k, l in product(range(2), repeat=2)
    ]
    objective = np.array([int(a == 1 and b == 1) for i, j, a, b in states] + [0, 0])
    A = np.vstack(groups + pcols + ncols)
    rhs = np.array([matrix[i][j] for i, j in product(range(2), repeat=2)] + list(pc) + list(nc))
    upper = np.array([matrix[i][j] for i, j, a, b in states] + list(unmatched))
    out = []
    for sense in (1, -1):
        solution = milp(
            sense * objective,
            integrality=np.ones(18),
            bounds=Bounds(np.zeros(18), upper),
            constraints=LinearConstraint(A, rhs, rhs),
            options={"mip_rel_gap": 0},
        )
        assert solution.success and solution.mip_gap == 0, solution.message
        witness = np.rint(solution.x).astype(int)
        assert np.allclose(solution.x, witness) and np.array_equal(A @ witness, rhs)
        assert np.all(witness >= 0) and np.all(witness <= upper)
        out.append(int(objective @ witness))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("label_dir", type=Path)
    p.add_argument("repository", type=Path)
    p.add_argument("receipt", type=Path)
    args = p.parse_args()
    r = json.loads(args.receipt.read_text())
    for source in r["label_sources"]:
        data = (args.label_dir / source["path"]).read_bytes()
        assert len(data) == source["bytes"]
        assert sha256(data).hexdigest() == source["sha256"]
    verify_census(args.label_dir, r["paired"])
    verify_marginals(args.repository, r)
    for run in r["reported_runs"]:
        a, b, c, d = run["recovered_correct_counts"]
        assert (
            milp_endpoints(
                r["paired"]["matched_pair_matrix"],
                r["paired"]["unmatched_negative_counts"],
                [a, c],
                [b, d],
            )
            == run["joint_correct_bounds"]
        ), run["model"]
    print(
        f"SQLite census, 60 class counts, 30 balanced cells, and "
        f"{2 * len(r['reported_runs'])} integer optimization endpoints verified."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Cannot disable verification assertions")
    main()
