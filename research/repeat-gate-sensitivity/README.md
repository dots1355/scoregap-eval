# Repeat-gate sensitivity: what five runs can and cannot establish

A reproducible methodology study initiated by gagezhang.

Repeated-agent evaluations sometimes screen tasks using a fixed number of
trials: a target configuration must score below a threshold while one or
more comparators must score above it. This is a useful operational rule for
finding candidates. It is not, by itself, proof of a genuine capability gap.

The tool separates two questions:

1. **What can be determined from recorded marginal counts?** If task
   identities have been removed from reports, the cross-model screening
   count may be unidentified even when every model's repeat histogram is
   exactly known.
2. **How often can the gate pass purely from finite-repeat variation?**
   With a specified hypothetical binary success probability and independent
   trials, exact binomial arithmetic describes the selection rate. This is
   a sensitivity calculation, not an estimate of any model's true probability.

No private tasks or model outputs are used. These are analysis tools for
fixed binary trials; they do not apply a binomial model to continuous rewards.

## 1. Same roster, unknown pairing

Let A contain the tasks on which the target meets its low criterion and
B_j contain tasks on which comparator j meets its high criterion. On a
common roster of N unique tasks, the gate accepts A intersect union(B_j).
If only a = |A| and b_j = |B_j| are known, the sharp possible range is

```
lower = max(0, a + max_j b_j - N)
upper = min(a, sum_j b_j)
```

The lower bound follows because the union contains each comparator set.
It is attained by nesting all comparator sets, allocating memberships
outside A first. The upper bound follows from the sum of comparator
cardinalities and the size of A. It is attained by filling uncovered
positions in A first, then assigning any remaining memberships to other
positions without repetition within a set. Thus neither bound requires
independence. The tool constructs synthetic endpoint witnesses.

These are **identification bounds**, not confidence intervals or future
acceptance predictions. They assume the same frozen roster and the given
marginal counts with no further pairing restrictions. If the joint rows are
available, directly compute the actual gate instead. If eligibility or
scoring definitions differ, reconcile them before using the formula.

### Public retrospective example

We use our earlier [pinned Terminal-Bench 2.1 repeat histogram
receipt](https://github.com/dots1355/scoregap-eval/blob/633333298dd708fea0a6077ec30f41f355ccad9d/research/terminalbench-repeat-histogram/receipt.json),
which was derived from [the upstream pinned public
leaderboard](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93)
under its published metric and rounding definitions. Its source hashes and
reconstruction checks are retained there. Only the 19 balanced
configurations with 89 tasks and five trials per task are included here.
The one 447-trial configuration is excluded, rather than choosing which
repeat to drop. The public histogram does not establish per-task labels.

For illustration define low as at most two successes in five trials and
high as at least three, requiring at least one of two comparators to be
high. There are 19 × C(18,2) = 2,907 distinct role assignments. For every
assignment, the maximum is the entire target-low set. In 1,037 cases zero
accepted tasks is also compatible with the same margins; none of the 2,907
is point-identified by the anonymous margins.

For instance two archived Gemini CLI configurations both have 293/445
successes. In the May 1 archive, 31 tasks are low; in the May 5 archive,
27 are low. With GLM-5.1 max Claude Code as the other comparator, using
May 1 as target permits **4–31** gate-accepted tasks; reversing the roles
permits **0–27**. These are exact feasible ranges, not actual overlap or
new model runs. Configurations are historical and differ in model/harness;
do not interpret a role assignment as a causal or controlled experiment.

## 2. Equal true probabilities can still produce apparent gaps

For n binary independent trials of a model with constant hypothetical
success probability p, let F(n,k,p) be the binomial lower-tail probability
of at most k successes. Define a = F(n,k,p_target) and
q_j = 1 - F(n,h-1,p_j) for comparator threshold h.

If model trial batches are mutually independent, the gate probability is
a × (1 - product_j(1 - q_j)). Without cross-model independence, but given
these same gate marginals, sharp probability bounds are
[max(0,a+max(q_j)-1), min(a,sum(q_j))]. This follows from the same set
argument, extending cardinalities to probability mass.

With five trials, the illustrative 2/3 cutoff, and equal p=1/2 in **all**
configurations, the independent gate passes with probability:

| Number of comparators | Gate probability |
|---:|---:|
| 1 | 25% |
| 2 | 37.5% |
| 5 | 48.4375% |

There is no true difference in this synthetic setting. Adding comparators
increases the opportunity to pass the screen. With two comparators and
equal p=2/5, the probability is about 36.46%. With equal p=1/2 and two
comparators, allowing arbitrary cross-model dependence gives 0–50%; it
does not license the independent 37.5% value.

More generally, when h=k+1, n is positive, and 0<=k<n, all K comparators
have the same p as the target, so q=1-a and the independent gate
probability is a(1-a^K). As p varies continuously from 0 to 1, a spans
[0,1]. Differentiating shows its maximum occurs at
a=(K+1)^(-1/K), with value K/(K+1) × (K+1)^(-1/K).
Even under equal performance, the largest possible selection rate with
two comparators is about 38.49%. This is an elementary calculation, not
a novel statistical theorem.

If a fresh, independent batch repeats the predeclared gate on a task
with these same fixed probabilities, the chance of *both* passes is
the square of the single-batch probability. For p=1/2 and two comparators,
that is 9/64 (14.0625%); conditional on the first batch passing, the
second's probability is still 3/8. Across heterogeneous tasks, selection
changes the task mixture, so squaring a pooled rate is invalid. Correlated
rollouts, reused seeds, shared environment failures, adaptive retries or
changing verifier versions invalidate the iid calculation.

## 3. How to use this for a real screen

- Freeze the task/version, verifier, scoring rule, model/harness/seed
  policy and planned trial roster before running.
- Preserve each attempt's score and status; ungraded or infrastructure
  failures are distinct from valid zero. Do not apply this binary tool to
  continuous mean scores, or silently remove unscored attempts.
- Separate candidate discovery from a new confirmation batch. Do not
  choose comparators after inspecting confirmation scores. Report all
  predeclared configurations, the number of candidates screened, and
  confirmation results; avoid inferring future success from accepted
  tasks alone.
- If the purpose is experimental evidence of a performance difference,
  predeclare a paired statistical design, multiplicity handling, and
  precision/power targets; a commercial threshold alone is not that test.

## Reproduce

Core calculation uses Python standard library only.

```sh
python gate.py margins 89 31 50 62
python gate.py iid --trials 5 --target-max 2 --comparator-min 3 \
  --target-p 1/2 --comparator-p 1/2 1/2
python -m unittest -v test_gate.py
```

The empirical receipt reproduces without any access to raw task or trial
data. From this directory:

```sh
curl -fL https://raw.githubusercontent.com/dots1355/scoregap-eval/633333298dd708fea0a6077ec30f41f355ccad9d/research/terminalbench-repeat-histogram/receipt.json -o /tmp/tb-repeat-receipt.json
python audit.py /tmp/tb-repeat-receipt.json > /tmp/repeat-gate.json
cmp receipt.json /tmp/repeat-gate.json
python verify.py /tmp/tb-repeat-receipt.json receipt.json
```

The last command requires NumPy and SciPy (tested SciPy 1.17.0); the tool
and receipt generation do not. The independent verifier uses an eight-cell
integer program, not the bound formula, to validate all 2,907 role
assignments with 1,628 distinct optimization endpoints and feasible integer
witnesses, plus 21 exact probability rows via bit-level enumeration. The main test suite checks all 4,680 small three-set panels and
783 independent trial probability cases by enumerating individual outcome
bits, including boundary and invalid inputs. The receipt binds source bytes
and the complete canonical assignment list by SHA-256. This is
computational verification, not external peer review, a live trial, or
proof of real model difficulty.
