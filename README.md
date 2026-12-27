# Scoregap

**Get the code:** clone this repository (`git clone https://github.com/dots1355/scoregap-eval.git`) or download the current branch's source ZIP. For the historical v0.2.0 release, use the [runnable custom ZIP](https://github.com/dots1355/scoregap-eval/releases/download/v0.2.0/scoregap-v0.2.0.zip); that tag's automatic source archives contain documentation only.
**Your model won on the rows that showed up. Would it win on the whole test?**

Scoregap audits a binary leaderboard against its official task list. It flags when a lead could flip, computes exact bounds without guessing why data is missing, and creates a standalone HTML report. No dependencies, uploads, or API keys.

## Run it
Requires Python 3.10 or later. From the project root:

```sh
python -m scoregap examples/roster.csv examples/results.csv --html scoregap.html
python -m unittest discover -s tests -v
```

Open `scoregap.html` locally. A pre-generated `examples/report.html` is included. Use `--fail-on-reversal` in CI if a strict lead on known-only rows must not be reversible. Exit codes: 0 normal, 1 reversal found with the flag enabled, 2 invalid input or output error. Reports are never overwritten.

## Input
- **Roster:** CSV with a `task_id` column. Use the benchmark's declared roster, not the union of submitted IDs.
- **Results:** CSV with `run,task_id,outcome`; outcome is `pass`, `fail`, or `unknown`. Absent entries are also unknown. If the benchmark defines a timeout as a failure, record it as `fail`.
- Every run must have at least one row. To represent a completely unobserved run, use one `unknown` row on a valid ID.
- Duplicate entries and off-roster tasks fail explicitly rather than silently changing the denominator.

## Read the result
In the included **synthetic** example, Fast has 45 successes out of 50 observed tasks (90%); Steady has 80/100 (80%). Fast's full-roster score could be 45%–95%. The apparent ten-point lead could instead be a 35-point loss or a 15-point win. A third run has complete low results and cannot beat either. See the report for all three pairwise comparisons.

For a roster of size N, p known passes and m unknown outcomes bound the score to [p/N, (p+m)/N]. For the gap A − B, subtract B's upper bound from A's lower bound, and B's lower bound from A's upper bound. Both limits are attainable when each unknown is unconstrained. These are identification bounds for a fixed roster, not confidence intervals or claims about performance on other tasks. See [Manski (2005)](https://doi.org/10.1016/j.ijar.2004.10.006) for context on missing-data bounds.

Project initiated by **gagezhang**. Methodology is established; this project implements a lightweight audit workflow with roster checks, a CI gate, and a shareable report. Outputs compare runs, not underlying models in isolation. The current tool is for binary results on one fixed, unweighted roster.

## Audit an export before publishing scores (v0.2)
If the source has unscored errors or exclusions, or you need a CI gate with a JSON report:

```sh
python -m scoregap.audit examples/audit/roster.csv examples/audit/results.csv \
  --claims examples/audit/claims.csv > audit.json
```

The example exits **1** even though all three claimed counts reconcile: four exported rows include an out-of-roster ID. The report distinguishes that from a missing roster ID and a recorded, unscored error. The ranking command above keeps its original format.

- `outcome`: `pass`, `fail`, `unknown`, `error`, or `excluded`. Use `fail` for failures that count in the official methodology. This tool does not remove excluded tasks from the declared roster or infer why an export is incomplete.
- Optional claims CSV: `run,export_rows,export_passed,roster_passed`. Export counts include every row; roster counts include only unique on-roster IDs. Claims are checked only for runs listed in that file.
- Exit 0 for structural checks passed; 1 for extras, duplicates, mismatched or orphan claims; 2 for invalid inputs. Add `--require-complete` to make any unscored roster task fail the gate.
- A duplicate ID is still matched to the roster but its outcomes are quarantined. SHA-256 fingerprints identify the inputs used to produce the deterministic report.
- The public MiniMax replay in `examples/reproduce_minimax.py` needs network access. From the project root run `python -m examples.reproduce_minimax`. It intentionally exits 1: 297 export rows match only 296 of 300 official IDs. The bundled JSON captures the observed discrepancy, not the missing results or an official ranking correction. [Pinned export](https://github.com/SWE-bench/experiments/blob/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/multilingual/20260216_mini-v2.0.0a0_minimax-2-5/per_instance_details.json) · [official roster](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual).

## Top-k uncertainty and exclusion witnesses

```sh
python -m scoregap.topk examples/topk/roster.csv examples/topk/results.csv \
  --runs examples/topk/runs.csv --k 2 --tie shared
```

An explicit planned-run CSV has a single `run` column. Unlike the ordinary
ranking command, this command includes runs with zero returned rows when a
manifest is supplied. Otherwise the scope is explicitly observed runs only.
Every run shares the same nonempty, unweighted binary task roster. Unknown
slots are unconstrained, and counts describe the frozen input, not a model
population.

Rank is 1 plus the number of runs ahead. `shared` counts only strictly higher
scores, `conservative` counts ties ahead of the focal run, and `fixed` breaks
ties by manifest order (earlier first). Fixed ties require `--runs`.
The two rank endpoints are each attainable; intermediate ranks need not be.
A guaranteed top-k result means the worst rank is at most k.

For each run, an exclusion witness lists the fewest unknown outcomes that
would have to pass to move it outside the top k. All other unknown outcomes
are assigned fail **only in that hypothetical completion**. A null witness
means exclusion is impossible under these assumptions, not that the real
missing results were successful. The JSON includes SHA-256 of the exact
input bytes read. Exit 0 means a valid report; 2 means invalid input.

## Mixed binary reward groups (planned rollout audit)

A mean reward of 0.5 does not tell you how many rollout groups have both a
pass and a fail. Audit **one declared binary task metric** over a frozen
planned group/slot roster, including groups with no returned results:

```sh
python -m scoregap.groups examples/groups/roster.csv examples/groups/results.csv \
  --metadata examples/groups/metadata.json
# Optional: a trusted exact pass count for the same full roster and scoring context
python -m scoregap.groups examples/groups/roster.csv examples/groups/results.csv \
  --metadata examples/groups/metadata.json --exact-total examples/groups/exact-total.json
```

- Roster columns: `group_id,slot_id,family`. Each group-slot pair is unique;
  a group belongs to exactly one family. A singleton cannot be mixed.
  Fields must be nonempty and without leading/trailing whitespace; IDs are
  not silently normalized.
- Result columns: `group_id,slot_id,outcome`. Only `pass` and `fail` are known
  binary values. `unknown`, `error`, `invalid`, `not_run`, `excluded`,
  `required_scorer_missing`, and an absent row remain distinct unknown
  statuses. If a failure or timeout counts as 0 under the frozen scoring
  policy, explicitly export `fail`. Off-roster and duplicate rows fail.
- Freeze eligibility before scoring. A genuinely non-applicable slot is
  not part of the planned binary universe. An excluded *planned* slot in
  this audit is still in the denominator as an unknown hypothetical
  completion, not silently removed.
- This is not an importer for raw reward heads, composite rewards, normalized
  advantages, or arbitrary float scores. A missing required scoring head
  must never be converted to a known value via fallback arithmetic. A
  legitimately non-applicable head may be omitted by the upstream frozen
  policy, but the resulting metric must still be binary. The tool cannot
  verify upstream head applicability, reward validity, or same-start state.

The required metadata JSON follows [this example](examples/groups/metadata.json).
Copy the schema, replacing all example declarations with the actual run ID,
metric ID/definition, scorer/config identity, stage (e.g. pre- or post-filter),
known-value policy, and SHA-256 values of the actual CSV bytes. Keep
`metric_kind` as `final_scalar_binary`, `denominator` as `planned_slots` and
`schema_version` as the integer 1. Record the context before interpreting
results; bind both CSV snapshots when exporting. To obtain a byte hash:
```sh
python -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" roster.csv
```

Only constrain the audit if you have an independently trustworthy **exact
integer** pass count on the full same-stage planned roster. The
[exact-total receipt](examples/groups/exact-total.json) uses the identical
context plus planned slot count and total passes. Do not substitute a
rounded mean, per-head total, post-filter total, or another run's value.
Matching metadata and hashes check declared consistency, not authenticity,
completeness of upstream provenance, or semantic correctness.

In the synthetic example, two groups of four each have one known fail.
The other six outcomes are unresolved. The unconditional mixed count is
0–2. A trusted exact 4/8 pass count forces both groups to be mixed. Each
family remains separately reported with **unconditional** bounds; the
tool does not allocate the aggregate to families. Both global endpoints
are attainable under the stated assumptions, but intermediate counts
need not be. No probabilities or claims of a learning effect are implied.
The JSON separates observed mixed groups, complete groups, known/unknown
slots and status counts, with input hashes. Exit 0 means a valid report;
2 means invalid input or a constrained computation above the work limit
(250,000 DP states or 20 million group-state combinations).
For large incomplete rosters, omit the optional exact total to use the
linear unconstrained calculation. Use `--summary-only` to omit per-group
rows while retaining overall and family counts.

### Paired label audit

Compare two binary scorers' recorded outcomes on **the same declared
group/slot roster**, retaining both scoring contexts:

```sh
python -m scoregap.paired examples/paired/roster.csv examples/paired/a.csv examples/paired/b.csv \
  --metadata-a examples/paired/metadata-a.json --metadata-b examples/paired/metadata-b.json \
  --by-family
```

The CSV and version-1 metadata formats are the same as for `scoregap.groups`.
Both receipts must match the exact roster and their own results bytes, and
declare the same run, stage, denominator and binary metric kind. The scorer,
metric definition and known-value policy can differ and are returned separately:
different labels need not measure the same construct. Alignment by declared
IDs and hashes cannot certify that outputs really came from the same run.
Rows omitted from an export are `absent`, not implicit failures. Result order
does not matter. Use the frozen roster to define which slots are in scope;
do not insert structurally inapplicable slots merely to make exports rectangular.

The report uses A for the first results file, B for the second:

- `slot_status_pairs` preserves all status pairs, including absent and invalid;
  `both_known_slot_pairs` is restricted to pass/fail on both sides.
- `slot_completion_bounds` gives sharp count endpoints for mismatches,
  A-only passes, B-only passes, and the signed pass-count difference B−A.
  Each non-pass/fail status hypothetically completes independently to 0 or 1.
  Endpoints for different metrics need not be simultaneously attainable.
- `mixed_status_pairs` classifies each whole group as mixed (both pass and
  fail already present), nonmixed (no completion can be mixed), or unresolved.
  A singleton is always nonmixed; an incomplete group can already be mixed.
  `mixed_status_completion_bounds` uses mixed as the positive event, not pass.
- `both_complete_group_mixed_pairs` is a different cohort: every slot is
  pass/fail in both files. The corresponding slot table and number of groups
  with any slot disagreement are reported separately. `groups_with_any_slot_disagreement_bounds`
  describes all registered groups.
- `both_known_slot_offset` reports how opposite directions offset in the net
  difference: pooled offset = two times the smaller directional disagreement
  count; within-group offset = sum of this quantity separately by group;
  between-group offset = pooled minus within-group. This is descriptive
  arithmetic over known slot pairs, not a gradient measure.

The default report includes aggregates only. `--by-family` adds one aggregate
per exact roster family. No ground-truth judgment, verifier superiority,
training readiness, sampling confidence interval, or learning guarantee is
inferred. A paired label discrepancy indicates where to investigate, not
which label is correct. Percentages and bounds must retain their corresponding
cohort denominator. The published [OpenR1 case study](research/openr1-label-audit/)
demonstrates why this separation matters for retained labels; it does not
establish the original rollout plan.

Family matrices and bound endpoints add to the overall counts. The pooled and
between-group offsets need not: opposite differences can also cancel across
families. Exit 0 means a valid report, not a quality pass; exit 2 means invalid
inputs. Memory use grows with the roster size (the CLI loads one roster and
both aligned outcomes); the aggregate-only Python API `PairAudit.add` accepts
one already-aligned group at a time and keeps no IDs.

To check against the published OpenR1 aggregate, use the exact projections
reproduced via [the case-study instructions](research/openr1-label-audit/REPRODUCE.md)
and run `python -m examples.paired.verify_openr1 PROJECTION_DIRECTORY` from
the repository root. This optional offline check verifies the 39 pinned
projection hashes and compares aggregate counters for all three scorer pairs.
It rejects altered projection bytes and does not export row-level data.

## First-error localization under partial annotation (v0.6)

First-error accuracy is a trajectory-level metric, not step accuracy. A judge
that returned no labels must not silently become a prediction of “no error”.
And when two judges share a partially annotated reference, subtracting their
separate accuracy intervals can be unnecessarily loose.

```sh
python -m scoregap.firsterror examples/firsterror/{roster,reference,a,b}.json --by-family
```

The command reads four JSON files, is offline, uses the Python standard library,
and reports integer count bounds (divide by the planned trajectory count for
accuracy or accuracy gaps). It does not emit raw step IDs. See the
[example files](examples/firsterror/) for complete input and output.

**Contract.** The roster must be declared independently of all observed labels.
Its `schema` is `scoregap.firsterror.roster.v1`, with a nonempty `roster_id`,
`label_protocol_id`, `stage`, and a `trajectories` array; each row has unique
`id`, `family`, and a nonempty, ordered list of unique `steps`. Step IDs are
strings local to their trajectory; order is declared by the roster, not
inferred from ID spelling or from prediction file order.

Each labels file has schema `scoregap.firsterror.labels.v1`, the SHA-256 of
the exact roster bytes, matching protocol and stage, its own distinct
`source_id`, and a `trajectories` map keyed by trajectory ID. A trajectory has
`status` and a `steps` map (step ID → integer `-1`, `0`, `1`, or JSON
`null`). Missing step IDs are unknown, not neutral. Statuses:

- `observed`: label evidence, which may be incomplete.
- `unresolved`: no known labels; permitted completions remain unknown.
- `failed`: a judge's explicitly failed output, assigned zero credit on the
  whole planned denominator. Any supplied labels are counted for raw coverage
  only, not for accuracy. Never use this status for the reference.
- An omitted trajectory is separately recorded as `absent`; it has no known
  labels and is NOT automatically a failure.

Select these statuses according to the scoring contract, not as a guess about
the missing data. Duplicate JSON keys, duplicate roster identities, off-roster
IDs, mismatched context, invalid labels, and unknown fields are rejected
(exit 2; no report). Hashes bind declared inputs, not the authenticity of their
contents or the correctness of a reference.

**Rule.** The earliest negative step in a complete sequence is its first
error; if there is none, “no error” is a real localization outcome. Under free
unknown completions, the feasible first-error positions are the unknown
positions before the first known negative plus that known negative; if there
is no known negative, the feasible positions are all unknown positions plus
“no error”. A missing label after a known first error cannot shift it earlier.

For each feasible reference first-error position, the tool determines whether
each judge is guaranteed correct, possibly correct, or cannot be correct, then
enumerates the at most four paired match outcomes under that *same* reference
position. A declared failed judge is always incorrect. Taking extrema across
positions and summing the per-trajectory extrema gives sharp endpoints for
each reported count, including B minus A, if all otherwise-unknown labels
complete independently (except for the one shared reference per trajectory).
Endpoints for different measures may require different completions; they are
not simultaneous or confidence intervals. A fixed zero gap does not imply
good absolute accuracy. If judges have identical known first-error positions
and the reference is unknown, either both match or neither does; their
individual accuracy can vary while their paired difference remains zero.

The synthetic example has four trajectories. Separate marginal accuracy bounds
give B−A in [-2, 3] matches; the shared reference tightens that to [-1, 2].
The output retains coverage, failure and absence separately, and optional
per-family counts. This is a diagnostic on the declared roster and local
label protocol, not an error-propagation rule, judgment of actual model quality,
or prediction of training impact.

The [archival case study](examples/firsterror/README.md) uses all 190 pairs of
archived AgentProcessBench judge runs. Under a **synthetic** mask hiding
1,744 of 8,509 reference step labels, the shared-reference rule certifies
72 strict pairwise leads; subtraction of separate marginal intervals
certifies none. The archived predictions are fixed, and failed outputs
receive zero credit under the stated diagnostic policy. The source
manifest, exact replay verifier, and aggregate receipt are included.
