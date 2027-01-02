"""Synthetic local HTTP+SQLite experiment; not a run or defect claim on any upstream task."""
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
from types import MappingProxyType

from webarena_verified.core.evaluation.evaluators.network_event_evaluator import NetworkEventEvaluator
from webarena_verified.types.config import WebArenaVerifiedConfig
from webarena_verified.types.eval import TaskEvalContext
from webarena_verified.types.task import WebArenaVerifiedTask
from webarena_verified.types.tracing import NetworkEvent, NetworkTrace


SCENARIOS = {
    "intended_change": [("/records/target/activate", {"state":"active"})],
    "wrong_value": [("/records/target/activate", {"state":"draft"})],
    "rejected": [("/records/target/activate", {"state":"invalid"})],
    "changed_then_restored": [("/records/target/activate", {"state":"active"}),
                               ("/records/target/restore", {"state":"draft"})],
    "collateral_change": [("/records/target/activate", {"state":"active"}),
                          ("/records/guard/activate", {"state":"active"})],
    "alternate_valid_route": [("/records/target/alternate", {"state":"active"})],
    "capture_missing": [("/records/target/activate", {"state":"active"})],
}


def run_case(name, db):
    with sqlite3.connect(db) as conn:
        conn.executescript("CREATE TABLE records(id TEXT PRIMARY KEY,state TEXT);"
                           "INSERT INTO records VALUES ('target','draft'),('guard','draft');")
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            parts = self.path.split("/")
            good = (len(parts)==4 and parts[1]=="records" and parts[2] in {"target","guard"}
                    and parts[3] in {"activate","restore","alternate"}
                    and body.get("state") in {"draft","active"})
            if good:
                with sqlite3.connect(db) as conn:
                    conn.execute("UPDATE records SET state=? WHERE id=?", (body["state"],parts[2]))
            payload = json.dumps({"ok":good}).encode()
            self.send_response(200 if good else 409)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server=HTTPServer(("127.0.0.1",0),Handler)
    worker=Thread(target=server.serve_forever,daemon=True)
    worker.start()
    host=f"http://127.0.0.1:{server.server_port}"
    events=[]
    try:
        for path,data in SCENARIOS[name]:
            request=json.dumps(data)
            client=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            headers={"Content-Type":"application/json","Accept":"application/json"}
            try:
                client.request("POST",path,body=request,headers=headers)
                response=client.getresponse()
                body=response.read().decode("utf8")
                events.append(NetworkEvent(data=MappingProxyType({
                    "request":{"url":host+path,"method":"POST",
                               "headers":[{"name":k,"value":v} for k,v in headers.items()],
                               "postData":{"mimeType":"application/json","text":request}},
                    "response":{"status":response.status,
                                "headers":[{"name":k,"value":v} for k,v in response.getheaders()],
                                "content":{"mimeType":"application/json","text":body}}
                })))
            finally:
                client.close()
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
    # The evaluator reads the captured request-response records, not the DB.
    task=WebArenaVerifiedTask.model_validate({
        "sites":["shopping"],"task_id":99999,"intent_template_id":99999,
        "start_urls":["__SHOPPING__"],"intent":"Activate target and leave guard unchanged.",
        "intent_template":"Synthetic task","instantiation_dict":{},"revision":1,
        "eval":[
            {"evaluator":"AgentResponseEvaluator","results_schema":{"type":"array"},
             "expected":{"task_type":"mutate","status":"SUCCESS"}},
            {"evaluator":"NetworkEventEvaluator",
             "expected":{"url":"__SHOPPING__/records/target/activate","http_method":"POST",
                         "post_data":{"state":"active"},"response_status":200,"response_content":{"ok":True}}}
        ]
    })
    trace=NetworkTrace(is_playwright=False,src_file=Path("synthetic.har"),
                       events=tuple([] if name=="capture_missing" else events))
    config=WebArenaVerifiedConfig(environments={"shopping":{"urls":[host]}})
    ctx=TaskEvalContext(task=task,network_trace=trace,config=config)
    result=NetworkEventEvaluator().evaluate(context=ctx,config=task.network_event_evaluator_cfgs[0])
    # Independent final-state oracle reads a fresh read-only SQLite connection.
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as conn:
        final=dict(conn.execute("SELECT id,state FROM records ORDER BY id"))
    return {
        "recorded_events":len(events),
        "evaluated_events":len(trace.events),
        "trace_status":str(result.status),
        "trace_score":result.score,
        "target_final":final["target"],
        "guard_final":final["guard"],
        "final_state_pass":final=={"target":"active","guard":"draft"},
    }


def run():
    with TemporaryDirectory() as directory:
        return {name:run_case(name,Path(directory)/f"{name}.sqlite") for name in SCENARIOS}


if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
