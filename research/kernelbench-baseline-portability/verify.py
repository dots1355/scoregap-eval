"""Independent integer-SQL replication of the aggregate receipt (no GPU)."""

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sqlite3


def check(root, receipt):
    conn = sqlite3.connect(":memory:")
    for alias, context, compiled in (
        ("ae", "H100_Modal", False),
        ("ac", "H100_Modal", True),
        ("be", "H100_PCIe_LambdaLabs", False),
        ("bc", "H100_PCIe_LambdaLabs", True),
    ):
        suffix = "_compile_inductor_default" if compiled else ""
        path = root / "results/timing" / context / f"baseline_time_torch{suffix}.json"
        raw = json.loads(path.read_text(), parse_float=Decimal)
        conn.execute(
            f"create table {alias}(level text, task text, lo integer, avg integer, hi integer, primary key(level,task))"
        )
        for level, rows in raw.items():
            for task, v in rows.items():
                scaled = [Decimal(v[k]) * 10**12 for k in ("min", "mean", "max")]
                assert all(x == int(x) and 0 < x < 10**15 for x in scaled)
                conn.execute(
                    f"insert into {alias} values(?,?,?,?,?)",
                    (level, task, *(int(x) for x in scaled)),
                )
    cases = 0
    for p, design in receipt["results"].items():
        n = int(Decimal(p) * 10)
        # Use integer comparisons, no ratio division or shared classifier.
        sql = f"""
        with x as (
          select ae.level, ae.task,
            (10*ae.avg>{n}*ac.avg) pa, (10*be.avg>{n}*bc.avg) pb,
            (10*ae.lo>{n}*ac.hi) amin, (10*ae.hi>{n}*ac.lo) amax,
            (10*be.lo>{n}*bc.hi) bmin, (10*be.hi>{n}*bc.lo) bmax
          from ae join ac using(level,task)
          join be using(level,task) join bc using(level,task)
        )
        select level,pa,pb,amin,amax,bmin,bmax,count(*) n
        from x group by level,pa,pb,amin,amax,bmin,bmax
        """
        groups = conn.execute(sql).fetchall()
        witness_sql = (
            sql[: sql.index("select level,pa,pb,amin,amax,bmin,bmax,count(*)")]
            + """
        select level,task,pa,pb,amin,bmin from x
        where (amin=1 and bmax=0) or (bmin=1 and amax=0)
        """
        )
        got = {
            (level, task, pa, pb, amin, bmin)
            for level, task, pa, pb, amin, bmin in conn.execute(witness_sql)
        }
        expected_witnesses = receipt["opposite_range_witnesses"][p]
        expected = {
            (
                v["level"],
                v["task"],
                *v["mean_labels"],
                v["range_labels"][0][0],
                v["range_labels"][1][0],
            )
            for v in expected_witnesses
        }
        assert got == expected and len(expected) == len(expected_witnesses)
        for witness in expected_witnesses:
            for alias, context, mode in (
                ("ae", "H100_Modal", "eager"),
                ("ac", "H100_Modal", "compile"),
                ("be", "H100_PCIe_LambdaLabs", "eager"),
                ("bc", "H100_PCIe_LambdaLabs", "compile"),
            ):
                actual = conn.execute(
                    f"select lo,avg,hi from {alias} where level=? and task=?",
                    (witness["level"], witness["task"]),
                ).fetchone()
                numbers = witness["timings"][f"{context}/{mode}"]
                assert actual == tuple(
                    int(Decimal(numbers[k]) * 10**12) for k in ("min", "mean", "max")
                )
        for scope, expected in design.items():
            mean, ranges = Counter(), Counter()
            counts = Counter()
            for level, pa, pb, amin, amax, bmin, bmax, k in groups:
                if scope != "all" and level != scope:
                    continue
                ra = str(amin) if amin == amax else "01"
                rb = str(bmin) if bmin == bmax else "01"
                mean[f"{pa}{pb}"] += k
                ranges[f"{ra}/{rb}"] += k
                # Direct formula, rather than audit.py's Cartesian enumeration.
                counts["both_lo"] += k * amin * bmin
                counts["both_hi"] += k * amax * bmax
                counts["diff_lo"] += k * int(amax < bmin or bmax < amin)
                counts["diff_hi"] += k * int(amax > bmin or bmax > amin)
                counts["net_lo"] += k * (bmin - amax)
                counts["net_hi"] += k * (bmax - amin)
            assert sum(mean.values()) == expected["n"]
            assert all(mean[k] == v for k, v in expected["mean_labels"].items())
            assert all(ranges[k] == v for k, v in expected["range_labels"].items())
            bounds = expected["cartesian_count_bounds"]
            assert bounds["both_pass"] == [counts["both_lo"], counts["both_hi"]]
            assert bounds["discordant"] == [counts["diff_lo"], counts["diff_hi"]]
            assert bounds["B_minus_A"] == [counts["net_lo"], counts["net_hi"]]
            cases += 4 + 9 + 6
    print(
        f"Independent SQL verified {cases} aggregate cells across 16 threshold/level panels and all opposite-range witnesses."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Cannot disable verification assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("receipt", type=Path)
    args = p.parse_args()
    check(args.source, json.loads(args.receipt.read_text()))
