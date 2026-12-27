# Reproducing the first-error example

`roster.json`, `reference.json`, `a.json`, `b.json` and `report.json` are
entirely synthetic. They demonstrate correct no-error predictions,
explicit failed judgments, omitted steps, omitted trajectories, shared
uncertainty and a future reference completion. Nothing is inferred from
a missing record.

Run from the Scoregap root:

```sh
python -m scoregap.firsterror examples/firsterror/{roster,reference,a,b}.json --by-family
```

For an archival validation, obtain the specific
[AgentProcessBench revision](https://github.com/RUCBM/AgentProcessBench/tree/0a42606b178a8c69d40c5765dc05c342f921e578)
separately; the benchmark is described by Fan et al.
([arXiv:2603.14465v1](https://arxiv.org/html/2603.14465v1), §3.1 and §4.1).
Run against an existing local checkout of that revision:

```sh
python -m examples.firsterror.verify_agentprocessbench /path/to/pinned/checkout
```

The verifier checks the SHA-256 and Git blob IDs of 84 source JSONL files
before processing their labels. It does not execute upstream code, retrieve
network resources, invoke a model, emit original rows, or require a key.
The committed source manifest and aggregate receipt contain no source
trajectory text or individual annotation sequences.

## Archived data with deterministic synthetic missingness

We use all 1,000 released trajectories and their 8,509 ordered assistant
steps, plus the 20 archived judge exports (20,000 prediction records).
All 175 flagged failures in this snapshot have all-null labels. Nonfailed
judgments are complete. The operational policy assigns failed judgments
zero credit; the underlying first-error sentinel problem was reported in
[upstream issue #4](https://github.com/RUCBM/AgentProcessBench/issues/4).
These are diagnostics, not an official regrade.

As a stress test only, we hide gold step ordinals with one of two periodic
rules, fixed independently of the label values: 0,4,8,... or 3,7,11,... in
each trajectory. No predictions are modified. These deliberately
incomplete references are counterfactual; the released references are
complete for this task.

| Gold labels hidden | Shared-reference strict lead | Separate-marginal strict lead | Total width, shared | Total width, separate |
|---|---:|---:|---:|---:|
| None | 189/190 pairs | 189/190 pairs | 0 | 0 |
| 0,4,8,… (2,531/8,509) | 0/190 | 0/190 | 68,676 | 225,758 |
| 3,7,11,… (1,744/8,509) | 72/190 | 0/190 | 37,805 | 121,657 |

A strict lead means that *every* permitted shared-reference completion
gives the same direction of the difference, with no tie. Each pair's
interval is in counts of correct localizations out of 1,000 trajectories.
The total width sums its interval width over all 190 unordered pairs;
pairs are not independent observations. A smaller interval is not a
larger accuracy score. The masking rules hide different numbers of
steps, so they do not identify the effect of position at equal coverage.

For example, under the second mask, the archived Llama-3.1-8B-Instruct
minus DeepSeek-V3.2 gap lies in [-219,-6] matches under shared-reference
completion, compared with the outer bound [-432,207] obtained by
subtracting separate marginal intervals. The complete-reference gap
under this failure policy is -152. The observed full-reference gap
falls inside every corresponding mask interval. The same rule tightens
all 190 pair intervals under either artificial mask. It does not imply
that missing gold labels in another corpus are random or that masked
annotation can safely substitute for full annotation on another task.

The independent candidate test checks each possible gold first error
against its entire preceding prefix. Given each candidate, it compares
the two complete judge localizations directly (or assigns zero for a
flagged failure). It matches the shared-reference algorithm's marginal
accuracy and difference endpoints for every pair under all three
policies. A SHA-256 of every ordered pair-record list is included in
`agentprocessbench-result.json` to check the full aggregate replay without
storing the long table. The result does not evaluate truth beyond the
released reference annotations or establish training effects.

Project initiated by gagezhang. Archival validation, not independent
human adjudication or a new theoretical accuracy claim.
