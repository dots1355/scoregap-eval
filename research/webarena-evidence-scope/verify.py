"""Independently project the upstream Pydantic models and aggregate in SQLite."""
import json
from pathlib import Path
import sqlite3
import sys

from webarena_verified.types.task import WebArenaVerifiedTask

root = Path(sys.argv[1])
expected = json.loads(Path(sys.argv[2]).read_text())
rows = json.loads((root / "assets/dataset/webarena-verified.json").read_text())
hard = set(json.loads((root / "assets/dataset/subsets/webarena-verified-hard.json").read_text())["task_ids"])
con = sqlite3.connect(":memory:")
con.executescript("""
CREATE TABLE task(id INTEGER PRIMARY KEY, kind TEXT, success INT, hard INT);
CREATE TABLE rule(id INTEGER, positive INT, write_method INT, content INT, explicit_status INT,
                  status_200 INT, any_event INT);
""")
for raw in rows:
    t=WebArenaVerifiedTask.model_validate(raw)
    con.execute("INSERT INTO task VALUES (?,?,?,?)", (
        t.task_id,str(t.expected_agent_response.task_type).lower(),
        str(t.expected_agent_response.status)=="SUCCESS",t.task_id in hard))
    for n in t.network_event_evaluator_cfgs:
        con.execute("INSERT INTO rule VALUES (?,?,?,?,?,?,?)", (
            t.task_id,not n.should_not_exist,
            n.expected.http_method.upper() in ("POST","PUT","PATCH","DELETE"),
            bool(n.expected.response_content or n.expected.response_cookies),
            "response_status" in n.expected.model_fields_set,
            n.expected.response_status==200,not n.last_event_only))
con.executescript("""
CREATE VIEW per_task AS SELECT task.*,
  count(rule.id) AS network,
  coalesce(sum(positive),0) AS positive,
  count(rule.id)-coalesce(sum(positive),0) AS negative,
  coalesce(sum(positive*write_method),0) AS method_write,
  coalesce(sum(positive*content),0) AS positive_content,
  coalesce(sum(explicit_status),0) AS explicit_status,
  count(rule.id)-coalesce(sum(explicit_status),0) AS default_status,
  coalesce(sum(status_200),0) AS effective_http_200,
  coalesce(sum(any_event),0) AS any_event
  FROM task LEFT JOIN rule USING (id) GROUP BY task.id;
""")
checks=0
for scope,cells in expected["scopes"].items():
    for name,ref in cells.items():
        kind,status = name.split("/")
        where={"all":"1","hard":"hard=1","nonhard":"hard=0"}[scope]
        params=[]
        if kind!="all":
            where+=" AND kind=?"
            params.append(kind)
        if status!="all":
            where+=" AND success=?"
            params.append(status=="success")
        cols={
            "tasks":"count(*)","response_only":"sum(network=0)",
            "tasks_any_network":"sum(network>0)","tasks_positive_network":"sum(positive>0)",
            "tasks_negative_network":"sum(negative>0)","tasks_positive_write_method":"sum(method_write>0)",
            "tasks_positive_content_or_cookies":"sum(positive_content>0)",
        }
        for m in ("network","positive","negative","method_write","positive_content",
                  "explicit_status","default_status","effective_http_200","any_event"):
            cols["rules_"+m]=f"sum({m})"
        for key,expr in cols.items():
            actual=con.execute(f"SELECT coalesce({expr},0) FROM per_task WHERE {where}",params).fetchone()[0]
            assert actual==ref[key],(scope,name,key,actual,ref[key])
            checks+=1
print(json.dumps({"independent_sql_scalar_checks":checks,"upstream_models":len(rows),
                  "network_rules":con.execute("SELECT count(*) FROM rule").fetchone()[0]},sort_keys=True,indent=2))
