"""Local validation on pinned AgentProcessBench data (no raw output)."""
import itertools
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from scoregap.firsterror import FirstErrorAudit

if not __debug__:
    raise RuntimeError("Run the verifier without Python optimization flags")
if len(sys.argv) != 2:
    raise SystemExit("Usage: python -m examples.firsterror.verify_agentprocessbench PINNED_CHECKOUT")
ROOT=Path(sys.argv[1])
HERE=Path(__file__).resolve().parent
manifest=json.loads((HERE/'agentprocessbench-sources.json').read_text())
assert manifest['revision']=='0a42606b178a8c69d40c5765dc05c342f921e578'
assert len(manifest['files'])==84
for receipt in manifest['files']:
    data=(ROOT/receipt['path']).read_bytes()
    assert len(data)==receipt['bytes']
    assert hashlib.sha256(data).hexdigest()==receipt['sha256']
    blob_header=f'blob {len(data)}\0'.encode()
    assert hashlib.sha1(blob_header+data).hexdigest()==receipt['git_blob']
del data
gold={}
for f in (ROOT/'data/AgentProcessBench').glob('*.jsonl'):
    for r in map(json.loads,f.open()):
        key=(f.stem,r['query_index'],r['sample_index'])
        steps=tuple(sorted(map(int,r['step_labels'])))
        assert key not in gold
        gold[key]=(steps,tuple(r['step_labels'][str(s)] for s in steps))
assert len(gold)==1000 and sum(len(x[0]) for x in gold.values())==8509
models={}
for folder in sorted((ROOT/'eval/results').iterdir()):
    if not folder.is_dir(): continue
    rows={}
    for f in folder.glob('*.jsonl'):
        for r in map(json.loads,f.open()):
            key=(r['dataset'],r['query_index'],r['sample_index'])
            assert key not in rows
            steps,ref=gold[key]
            label=tuple(r['step_labels'][str(s)] for s in steps)
            status="failed" if r['comment'].strip().startswith("llm_annotate_failed:") else "observed"
            assert (all(x is None for x in label) if status=="failed" else all(x is not None for x in label))
            rows[key]=(label,status)
    assert set(rows)==set(gold)
    models[folder.name.strip()]=rows
assert len(models)==20

def direct_first(label):
    return next((i for i,x in enumerate(label) if x==-1),None)

def possible_reference(masked):
    # Independent candidate test: first at i iff i allows error and
    # all earlier positions allow non-error. No-error iff all allow non-error.
    return [i for i in range(len(masked)) if masked[i] in (-1,None)
            and -1 not in masked[:i]] + ([None] if -1 not in masked else [])

def direct_score(t,label,status):
    return int(status!="failed" and t==direct_first(label))

def masked(label, mode):
    return tuple(None if i%4==int(mode[-1]) else x for i,x in enumerate(label)) if mode.startswith("every_fourth") else label

baseline={model:sum(direct_score(direct_first(gold[key][1]), label, status)
                    for key,(label,status) in rows.items())
          for model,rows in models.items()}
summary={}
for mode in ("complete","every_fourth_0","every_fourth_3"):
    outputs=[]; c=Counter()
    for a,b in itertools.combinations(models,2):
        audit=FirstErrorAudit(); independent=[0,0,0,0,0,0]
        true_a=true_b=0
        for key,(_,label) in gold.items():
            r=masked(label,mode)
            al,sa=models[a][key]; bl,sb=models[b][key]
            audit.add(r,al,bl,status_a=sa,status_b=sb)
            opts=possible_reference(r)
            vals=[(direct_score(t,al,sa), direct_score(t,bl,sb)) for t in opts]
            cols=tuple(zip(*((x,y,y-x) for x,y in vals)))
            for idx, col in enumerate(cols):
                independent[2*idx]+=min(col)
                independent[2*idx+1]+=max(col)
            truth=direct_first(label)
            true_a+=direct_score(truth,al,sa)
            true_b+=direct_score(truth,bl,sb)
        report=audit.report()
        bounds=report['match_count_bounds']
        for i,k in enumerate(('a_matches','b_matches','b_minus_a')):
            assert [bounds[k]['min'],bounds[k]['max']]==independent[2*i:2*i+2]
        assert true_a==baseline[a]
        assert true_b==baseline[b]
        joint=bounds['b_minus_a']; loose=report['separate_marginal_b_minus_a_outer_bound']
        assert loose['min']<=joint['min']<=true_b-true_a<=joint['max']<=loose['max']
        c['pairs']+=1
        c['narrower_pairs']+=int(joint!=loose)
        c['joint_width_sum']+=joint['max']-joint['min']
        c['loose_width_sum']+=loose['max']-loose['min']
        c['joint_strict_lead_pairs']+=int(joint['min']>0 or joint['max']<0)
        c['loose_strict_lead_pairs']+=int(loose['min']>0 or loose['max']<0)
        c['tighter_trajectory_pair_cases']+=report['shared_reference_strictly_tighter_trajectories']
        if mode=='complete':
            assert joint['min']==joint['max']==true_b-true_a
        outputs.append({'a':a,'b':b,'observed_full_delta':true_b-true_a,
                        'shared':joint,'loose':loose})
    summary[mode]={
        'summary':dict(c),
        'pair_records_sha256':hashlib.sha256(
            json.dumps(outputs,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        'example_pair':next(r for r in outputs if r['a']=='DeepSeek-V3.2' and
                            r['b']=='Llama-3.1-8B-Instruct'),
    }
summary['mask']={'rule':'hide indices i congruent to 0 or 3 modulo 4 in each ordered gold trajectory, separate policies',
                 'hidden_steps_offset_0':sum((len(x[1])+3)//4 for x in gold.values()),
                 'hidden_steps_offset_3':sum(len(x[1])//4 for x in gold.values()),'full_steps':8509,
                 'note':'synthetic diagnostic, not real missing annotation'}
summary['failure_strict_first_matches']=baseline
summary['source_revision']=manifest['revision']
expected=json.loads((HERE/'agentprocessbench-result.json').read_text())
assert summary==expected, 'aggregate replay differs'
print('Verified 84 source files, 20 runs, 190 pairs × 3 policies; '
      'all aggregate results match the example.')
