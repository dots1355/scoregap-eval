# Network evidence is not a final-state oracle

A reproducible measurement study commissioned by **gagezhang**, with AI-assisted implementation and verification. It combines a declaration inventory of a public benchmark with a separate synthetic local HTTP/SQLite experiment. Neither is a model evaluation or a claim of a defect in an upstream task.

## 1. Frozen benchmark inventory

WebArena-Verified documents exactly one response evaluator per task and zero or more network event evaluators. We inspected its pinned dataset at commit **6473f72db5dcefc97b5725b59e734504edc28a21** (Apache-2.0 repository; results are aggregates, not redistributed tasks or answers).

| Expected operation | Tasks | Response-only | Positive network rule | Positive write-method rule | Positive response content/cookie rule |
|---|---:|---:|---:|---:|---:|
| Retrieve | 325 | 320 | 5 | 0 | 0 |
| Navigate | 113 | 0 | 113 | 10 | 0 |
| Mutate | 374 | 4 | 370 | 356 | 20 |
| All | 812 | 324 | 488 | 366 | 20 |

Columns are **task counts**, not disjoint categories. Positive means not marked `should_not_exist`; write method means POST, PUT, PATCH or DELETE, not evidence that the operation actually wrote. Content/cookie means a positive network rule declares a nonempty expected response-content or response-cookie field. Other rules can still compare URL, method, status, payload, or query values; a field's inclusion is not a guarantee of comprehensive coverage.

For the 364 mutate tasks expecting SUCCESS, all 364 declare a positive network rule, 356 declare a positive write-method rule and 20 a positive content/cookie rule. The four response-only mutate tasks all expect a non-success status. There are 663 network rules, eight negative and six configured to allow any matching event. **286 rules omit response_status in JSON, but the upstream schema defaults it to 200**; counting absent keys as unchecked status would be incorrect. All 663 have an effective status (287 are 200). We count declarations and defaults, not whether a negative rule compares all fields in practice.

The 258-task official Hard subset contains 187 tasks with positive network rules (72.48%); the 554 remaining tasks contain 301 (54.33%). Their operation mix differs, so this is not evidence of relative difficulty or causality. The two subsets partition all 812 task IDs.

## 2. Separate local test: evidence scope vs end state

We ran seven freshly reset two-record SQLite databases. An actual loopback HTTP server performs transactions, and a client records the real HTTP payload/status/body into parsed network-event objects. The official pinned `NetworkEventEvaluator` (not a reimplementation) evaluates one custom synthetic rule requiring the intended endpoint, POST content, HTTP 200 and response JSON. A separate read-only database query checks the complete final two-record state. No live benchmark service, browser, agent/model, customer material, or published task answers were used.

Synthetic goal: activate target and leave guard unchanged.

| Control | Trace rule | Final-state oracle |
|---|---|---|
| Intended change | Pass | Pass |
| Wrong value | Fail | Fail |
| Rejected request | Fail | Fail |
| Intended change followed by restoration | Pass | Fail |
| Intended change plus collateral state change | Pass | Fail |
| Equivalent allowed endpoint not in rule | Fail | Pass |
| Real correct change, capture deliberately withheld | Fail | Pass |

This intentionally narrow synthetic rule tests the event, whereas the final-state oracle tests both records. The two rules are not interchangeable. The alternate route is valid under the hypothetical state-only goal, not necessarily under a real benchmark's specified path; the withheld record is an observability control, not evidence of agent failure. The synthetic trace objects are built from actual local HTTP responses, not from a real browser HAR capture. No real upstream task has been shown to accept an invalid final state.

## 3. Implications for evaluation design

When final persisted state matters, bind the response, trace, reset state, and an independently captured terminal state to the same trial. Check the desired delta and protected invariants, including negative controls. When the intended process or provenance matters, a final state alone can be insufficient. Keep missing or untrusted evidence distinct from genuine task failure and declare which kinds of evidence are mandatory. Do not require a trace for every retrieval task merely because it is available: the answer may itself be the defined outcome. These observations do not replace the benchmark's own contract.

## 4. Reproduce

Requires Python 3.12, Git, network access only for installing upstream dependencies, and local loopback binding. The test opens no external service, uses no API keys, and does not execute agent trajectories.

```sh
git clone https://github.com/ServiceNow/webarena-verified.git upstream
git -C upstream checkout 6473f72db5dcefc97b5725b59e734504edc28a21
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps ./upstream
python audit.py upstream > results-reproduced.json
cmp results-reproduced.json results.json
python verify.py upstream results-reproduced.json > verification-reproduced.json
cmp verification-reproduced.json verification.json
python replay_scope.py > replay-reproduced.json
cmp replay-reproduced.json replay-results.json
python -m unittest -v
```

The independent checker uses the installed upstream Pydantic models (so defaults are actually materialized), reconstructs the per-task projection in SQLite, and compares all 576 aggregate scalars across 36 scope/operation/status cells. All 812 models and 663 network rules were parsed. Five unit tests, including replay of all seven actual local cases, passed. The independent aggregate computation is not independent peer review. Source data SHA-256 hashes are embedded in results.json; runtime was Python 3.12.16, upstream package 1.2.3.

Primary references:
- [Frozen source and dataset](https://github.com/ServiceNow/webarena-verified/tree/6473f72db5dcefc97b5725b59e734504edc28a21)
- [Evaluation contract](https://github.com/ServiceNow/webarena-verified/blob/6473f72db5dcefc97b5725b59e734504edc28a21/docs/evaluation/index.md)
- [Network event evidence and documented limitations](https://github.com/ServiceNow/webarena-verified/blob/6473f72db5dcefc97b5725b59e734504edc28a21/docs/evaluation/network_event_based_evaluation.md)
- [Defaults and schema](https://github.com/ServiceNow/webarena-verified/blob/6473f72db5dcefc97b5725b59e734504edc28a21/src/webarena_verified/types/task.py)
