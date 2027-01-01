"""Independent relational check of aggregate results against source parquet."""
import argparse
import ast
import json
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq


def verify(data, expected):
    db = sqlite3.connect(":memory:")
    db.create_function("strip_text", 1, str.strip)
    db.create_function("collapse", 1, lambda s: " ".join(s.split()))
    fields = ("fail_to_pass", "pass_to_pass", "selected_test_files_to_run")
    rows = {}
    checks = 0
    for c, name in (("v1", "old"), ("default", "new"), ("hard", "hard")):
        table = pq.read_table(data / (c + ".parquet"))
        cols = table.column_names
        db.execute(f"CREATE TABLE {name} ({','.join(f'\"{f}\"' for f in cols)}, PRIMARY KEY(instance_id))")
        db.executemany(f"INSERT INTO {name} VALUES ({','.join('?' for _ in cols)})",
                       zip(*(table[k].to_pylist() for k in cols)))
        rows[name] = cols
        db.execute(f"CREATE TABLE {name}_members (id, field, pos, value, PRIMARY KEY(id,field,value))")
        for field in fields:
            members = ((key, field, pos, item)
                       for key, value in db.execute(f"SELECT instance_id,{field} FROM {name}")
                       for pos, item in enumerate(ast.literal_eval(value) if name == "old" and field == "fail_to_pass" else json.loads(value)))
            db.executemany(f"INSERT INTO {name}_members VALUES (?,?,?,?)", members)
    def assert_equal(actual, wanted):
        nonlocal checks
        if actual != wanted:
            raise AssertionError((actual, wanted))
        checks += 1
    def scalar(query):
        return db.execute(query).fetchone()[0]
    assert_equal([scalar(f"SELECT count(*) FROM {t}") for t in ("old", "new", "hard")], expected["roster"])
    assert_equal(scalar("SELECT count(*) FROM old WHERE instance_id NOT IN (SELECT instance_id FROM new)"), expected["dropped"])
    assert_equal(scalar("SELECT count(*) FROM new WHERE instance_id NOT IN (SELECT instance_id FROM old)"), 0)
    assert_equal(scalar("SELECT count(*) FROM (SELECT * FROM hard EXCEPT SELECT * FROM new)"), 0)
    assert_equal(scalar("SELECT count(*) FROM (SELECT instance_id FROM new WHERE hard=1 EXCEPT SELECT instance_id FROM hard)"), 0)
    assert_equal(scalar("SELECT count(*) FROM (SELECT instance_id FROM hard EXCEPT SELECT instance_id FROM new WHERE hard=1)"), 0)
    join = " FROM old a JOIN new b USING(instance_id)"
    for f, n in expected["raw_field_changes"].items():
        assert_equal(scalar(f'SELECT count(*) {join} WHERE a."{f}" IS NOT b."{f}"'), n)
    for f, results in expected["prompt_fields"].items():
        for mode, n in results.items():
            fn = {"raw": "", "strip": "strip_text", "whitespace_collapsed": "collapse"}[mode]
            assert_equal(scalar(f'SELECT count(*) {join} WHERE {fn}(a."{f}") IS NOT {fn}(b."{f}")'), n)
    for f in fields:
        # Compare membership via two anti-joins, restricted to the nested roster.
        for mode, cols in (("set", "id,field,value"), ("sequence", "id,field,pos,value")):
            a = f"SELECT {cols} FROM old_members WHERE id IN (SELECT instance_id FROM new) AND field=?"
            b = f"SELECT {cols} FROM new_members WHERE field=?"
            sql = f"SELECT DISTINCT id FROM (SELECT * FROM ({a} EXCEPT {b}) UNION ALL SELECT * FROM ({b} EXCEPT {a}))"
            ids = db.execute(sql, (f, f, f, f)).fetchall()
            db.execute(f"CREATE TABLE {f}_{mode} (id PRIMARY KEY)")
            db.executemany(f"INSERT INTO {f}_{mode} VALUES (?)", ids)
            assert_equal(len(ids), expected["list_fields"][f][mode])
        assert_equal(scalar(f"SELECT count(*) FROM {f}_sequence WHERE id NOT IN (SELECT id FROM {f}_set)"), expected["list_fields"][f]["order_only"])
    tests = " OR ".join(f"a.instance_id IN (SELECT id FROM {f}_set)" for f in fields)
    txt = " OR ".join(f"strip_text(a.{f}) <> strip_text(b.{f})" for f in expected["prompt_fields"])
    groups = f"SELECT CAST(({txt}) AS TEXT)||CAST(({tests}) AS TEXT)||CAST(a.test_patch<>b.test_patch AS TEXT)||CAST(a.patch<>b.patch AS TEXT) AS flag,count(*){join}"
    for cohort, where in (("all", ""), ("hard", " WHERE b.instance_id IN (SELECT instance_id FROM hard)")):
        assert_equal(dict(db.execute(groups + where + " GROUP BY flag")), expected["joint_counts"][cohort])
    for f, counts in expected["composition_v1_v2_hard"].items():
        for k, sizes in counts.items():
            assert_equal([db.execute(f"SELECT count(*) FROM {t} WHERE {f}=?", (k,)).fetchone()[0]
                          for t in ("old", "new", "hard")], sizes)
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    print(json.dumps({"independent_SQL_checks": verify(args.data, json.loads(args.result.read_text()))}, sort_keys=True))
