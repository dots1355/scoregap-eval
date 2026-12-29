"""Independent relational aggregation of checkpoint metadata (SQLite)."""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3


def near(a, b):
    assert abs(float(a) - float(b)) < 6e-8, (a, b)


def verify_run(rows, expected, exact_rows):
    with sqlite3.connect(":memory:") as db:
        db.executescript(
            """
            create table tasks(id text primary key, recon int, source text,
                               duration real, final real);
            create table checkpoints(id text, minute real, reward real);
        """
        )
        for row in rows:
            # Independent split rule: the released inventory has no final
            # double-underscore numeric suffix, as described in the source.
            tail = row["task"].rsplit("__", 1)
            recon = len(tail) == 2 and tail[1].isdigit()
            db.execute(
                "insert into tasks values(?,?,?,?,?)",
                (row["task"], recon, row["reward_source"], row["minutes"], row["reward"]),
            )
            db.executemany(
                "insert into checkpoints values(?,?,?)",
                [(row["task"], x["minutes"], x["reward"]) for x in row["checkpoints"]],
            )
        assert db.execute("select count(*) from tasks").fetchone()[0] == 77
        counts = dict(
            db.execute(
                """
            select case
              when recon then 'reconstruction_excluded'
              when source='result.json' then 'final_result'
              when source like 'disqualified%' then 'disqualified'
              when source like 'policy_blocked%' then 'policy_blocked'
              when source like 'last%' then 'checkpoint_fallback'
              when source is null and final is null then 'missing_final'
              else 'unexpected' end as k,count(*) from tasks group by k
        """
            ).fetchall()
        )
        db.executescript(
            """
            create view eligible as
              select t.id,c.minute,c.reward,t.final
              from tasks t join checkpoints c using(id)
              where not t.recon and t.source='result.json'
                and c.reward is not null and c.minute>=0
                and c.minute<=t.duration and c.minute<=180;
            create view groups as
              select id,count(*) as n,avg(reward) as m,sum(reward) as s,
                     max(max(reward),final) as peak,final
              from eligible group by id;
        """
        )
        for field, cond in (
            ("null_events_excluded", "c.minute is null or c.reward is null"),
            (
                "outside_recorded_duration_excluded",
                "c.minute is not null and c.reward is not null and (c.minute<0 or c.minute>t.duration)",
            ),
            (
                "beyond_180_excluded",
                "c.reward is not null and c.minute>180 and c.minute<=t.duration",
            ),
        ):
            n = db.execute(
                "select count(*) from tasks t join checkpoints c using(id) "
                f"where not t.recon and t.source='result.json' and ({cond})"
            ).fetchone()[0]
            if n:
                counts[field] = n
        n = db.execute(
            """
            select count(*) from tasks where not recon and source='result.json'
            and not exists (select 1 from eligible where eligible.id=tasks.id)
        """
        ).fetchone()[0]
        if n:
            counts["without_eligible_checkpoint"] = n
        assert counts == expected["cohort_counts"]

        def check_group(relation, result):
            n, k, m, pooled, max_n, sq_n = db.execute(
                f"select count(*),sum(n),avg(m),sum(s)/sum(n),max(n),sum(n*n) from ({relation})"
            ).fetchone()
            assert n == result["tasks"] and (k or 0) == result["events"]
            if n:
                assert max_n == result["max_task_events"]
                near(m, result["equal_task_mean"])
                near(pooled, result["event_pooled_mean"])
                near(pooled - m, result["pooled_minus_equal"])
                near(max_n / k, result["max_task_event_share"])
                near(1 / n, result["equal_task_share"])
                near(k * k / sq_n, result["weight_concentration_equivalent_tasks"])

        check_group("select * from groups", expected["all_checkpoint_events"])
        for i, result in enumerate(expected["time_bins"]):
            # 180 belongs to the final closed interval.
            check_group(
                "select id,count(*) n,avg(reward) m,sum(reward) s from eligible "
                f"where minute>={30*i} and "
                + ("minute<=180" if i == 5 else f"minute<{30*(i+1)}")
                + " group by id",
                result,
            )
        n, f, p, gap, f95, p95, f1, p1 = db.execute(
            """
            select count(*),avg(final),avg(peak),avg(peak-final),
             sum(final>=0.95),sum(peak>=0.95),sum(final=1),sum(peak=1) from groups
        """
        ).fetchone()
        v = expected["peak_vs_final"]
        assert (n, f95, p95, f1, p1) == (
            v["paired_tasks"],
            v["final_ge_0.95"],
            v["peak_ge_0.95"],
            v["final_eq_1"],
            v["peak_eq_1"],
        )
        near(f, v["final_mean"])
        near(p, v["retrospective_peak_mean"])
        near(gap, v["mean_peak_gap"])
        # Compare exact decimal gap thresholds independently of SQL floats.
        gaps = []
        for row in exact_rows:
            parts = row["task"].rsplit("__", 1)
            if (len(parts) == 2 and parts[1].isdigit()) or row["reward_source"] != "result.json":
                continue
            values = [
                Decimal(c["reward"])
                for c in row["checkpoints"]
                if c["reward"] is not None
                and c["minutes"] is not None
                and 0 <= c["minutes"] <= min(row["minutes"], 180)
            ]
            if values:
                final = Decimal(row["reward"])
                gaps.append(max([final, *values]) - final)
        assert len(gaps) == n
        for threshold in (Decimal("0.01"), Decimal("0.05")):
            assert sum(g > threshold for g in gaps) == v[f"gap_gt_{threshold}"]
        return 7


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source_directory", type=Path)
    p.add_argument("receipt", type=Path)
    args = p.parse_args()
    result = json.loads(args.receipt.read_text())
    manifest = Path(__file__).with_name("source-manifest.json").read_bytes()
    assert sha256(manifest).hexdigest() == result["source_manifest_sha256"]
    files = {x["name"]: x for x in json.loads(manifest)}
    names = [run["configuration"] + ".json" for run in result["runs"]]
    assert len(names) == len(set(names)) == 15
    assert set(names) == {name for name in files if name.endswith(".json")}
    total = 0
    for run in result["runs"]:
        name = run["configuration"] + ".json"
        raw = (args.source_directory / "scores" / name).read_bytes()
        assert sha256(raw).hexdigest() == files[name]["sha256"]
        total += verify_run(
            json.loads(raw)["tasks"], run, json.loads(raw, parse_float=Decimal)["tasks"]
        )
    assert total == 105
    print(
        "SQLite independently reproduced 105 weight-aggregation cells and 15 peak/final comparisons."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification assertions must be enabled")
    main()
