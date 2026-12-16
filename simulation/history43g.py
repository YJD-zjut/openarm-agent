"""Offline archive inspection only. Run from simulation/. No task imports."""
import hashlib,json,subprocess
from pathlib import Path as P
from collections import Counter,defaultdict
root=P('../../..');out=P('../../g43/release')
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def find(pattern):
 return [P(p) for p in subprocess.check_output(['find',str(root),'-type','f','-name',pattern]).decode().splitlines() if '/runs/' in p]
refs=defaultdict(list)
for f in find('run.json'):
 try:refs[read(f)['run']].append(str(f).split('/runs/')[-1][:-9])
 except (KeyError,ValueError,TypeError):pass
seen=set();schemas={};rows=[]
for f in sorted(find('0.request.json')):
 d=f.parent
 if len(d.name)!=32 and d.name!='panda10':continue
 q=(d.name,sha(f))
 if q in seen:continue
 seen.add(q)
 meta=read(d/'config.json') if (d/'config.json').exists() else {}
 ev=read(d/'events.json') if (d/'events.json').exists() else {}
 ids=sorted(int(a.name.split('.')[0]) for a in d.glob('*.request.json') if a.name.split('.')[0].isdigit())
 profiles=Counter();calls=Counter();motion=Counter();sources=Counter();entry=[]
 for i in ids:
    base=d/str(i);req=base.with_suffix('.request.json');vis=base.with_suffix('.visible.json')
    p=vis if vis.exists() else req
    data=read(p)
    if not isinstance(data,dict) or not data.get('tools'):continue
    schema={t['function']['name']:list(t['function'].get('parameters',{}).get('properties',{})) for t in data['tools']}
    sid=hashlib.sha256(json.dumps(schema,sort_keys=True).encode()).hexdigest()[:12]
    schemas[sid]=schema;profiles[sid]+=1
    z=base.with_suffix('.response.json')
    if z.exists():
        a=read(z)
        for c in (a.get('choices') or [])[:1]:
            for t in c['message'].get('tool_calls') or []:
                g=t['function'];n=g['name'];calls[n]+=1
                try:args=json.loads(g['arguments'])
                except Exception:continue
                if n in ['execute_robot_action','execute_grasp_attempt','place_on_support','execute_pose','move_pose','probe_motion']:
                    motion[n+':'+str(args.get('action',''))+(' via' if args.get('via_world_m') else '')]+=1
    entry.append((i,sid,sha(p),sha(z) if z.exists() else None))
 if not profiles:continue
 for x in (d/(d.name+'.jsonl')).read_text().splitlines() if (d/(d.name+'.jsonl')).exists() else []:
    v=json.loads(x)
    if v['kind']=='proposal':sources[v['source']]+=1
 rows.append(dict(run=d.name,folder=str(d.relative_to(root)).split('/runs/')[0],case=meta.get('case'),refs=sorted(set(refs[d.name])),profiles=profiles,calls=calls,motion=motion,sources=sources,term=ev.get('termination'),files=entry))
(out/'interfaces.json').write_text(json.dumps(schemas,indent=2))
(out/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
for k,v in schemas.items():
 rr=[x for x in rows if k in x['profiles']]
 print(k,len(rr),sum(x['profiles'][k] for x in rr),','.join(v),rr[0]['folder'][:20])
print('total',len(rows),sum(len(x['files']) for x in rows))
import csv
def label(schema):
 if 'probe_motion' in schema:return 'OSC'
 if 'execute_robot_action' in schema:return 'Mix' if 'execute_grasp_attempt' in schema else 'Basic'
 if 'execute_grasp_attempt' in schema:return 'Macro'
 return 'Read'
def table(v,r):
 counts=Counter()
 for x in r:
    counts[label(schemas[next(iter(x['profiles']))])]+=1
 used=Counter(n.split(':')[0] for x in r for n in set(k.split(':')[0] for k in x['motion']))
 print(v,len(r),dict(counts),dict(used))
 return [v,len(r)]+[counts[k] for k in ['Basic','Mix','Macro','OSC','Read']]+[used[k] for k in ['execute_robot_action','execute_pose','execute_grasp_attempt','place_on_support','probe_motion']]
byid={x['run']:x for x in rows}
assert len(byid)==len(rows)
with (out/'cohorts.tsv').open('w') as f:
 w=csv.writer(f,delimiter='\t')
 w.writerow('version N Basic Mix Macro OSC Read execute_robot_action execute_pose execute_grasp_attempt place_on_support probe_motion'.split())
 w.writerow(table('01_archive',[x for x in rows if x['folder']=='hc/g43/early']))
 for n in range(2,11):
    file=root/f'v{n:02}'/('score.csv' if n==10 else ('release/metrics.csv' if n<4 else 'release/natural.csv'))
    orig=list(csv.DictReader(file.open()))
    rr=[byid[z['run']] for z in orig]
    for z,x in zip(orig,rr):x['matched']=str(file.relative_to(root));x['csv_sha']=sha(file)
    w.writerow(table(str(n),rr))
 w.writerow(table('10-Panda',[byid['panda10']]))
 w.writerow(table('target_id',[x for x in rows if any('target_id' in schemas[k].get('place_on_support',[]) for k in x['profiles'])]))
(out/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
