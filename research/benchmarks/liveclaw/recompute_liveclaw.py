import json, gzip, math, sys
from pathlib import Path
base=Path(sys.argv[1])
nag=json.load(open(base/'results'/'nagrody_po_podmianie.json',encoding='utf-8'))
jr=json.load(open(base/'results'/'judge_rewards.json',encoding='utf-8'))
by={}
for u in jr:
    r=u.get('reward')
    if r is None: continue
    by.setdefault(u['task'],[]).append((u.get('trial_dir',''), float(r)))
judge={}
for t,items in by.items():
    items.sort(key=lambda x:x[0]); judge[t]=[r for _,r in items]
per={}
for task in sorted(nag):
    rs=list(nag[task])
    if task in judge and len(judge[task])==len(rs): rs=list(judge[task])
    per[task]=rs
vals=[sum(v)/len(v)*100 for v in per.values()]
n=len(vals); mean=sum(vals)/n
se=math.sqrt(sum((x-mean)**2 for x in vals)/(n*(n-1)))
print(f"n={n} avg3={mean:.4f} stderr={se:.4f}")
# verify jsonl
rows=[]
with gzip.open(base/'results'/'bielik-11b-v3.1.jsonl.gz','rt',encoding='utf-8') as f:
    for line in f:
        if line.strip(): rows.append(json.loads(line))
print('rows',len(rows))
# recompute from jsonl
from collections import defaultdict
g=defaultdict(list)
for r in rows: g[r['task_id']].append(float(r['score']))
vals2=[sum(v)/len(v)*100 for v in g.values()]
n2=len(vals2); mean2=sum(vals2)/n2; se2=math.sqrt(sum((x-mean2)**2 for x in vals2)/(n2*(n2-1)))
print(f"jsonl n={n2} avg3={mean2:.4f} stderr={se2:.4f}")
