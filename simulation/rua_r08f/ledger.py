"""Exit-only R08-F evidence, across primary and motion-time local requests.

Run from simulation. This module has no actuator, network or inference entry.
Do not substitute a worker report for the missing verified suffix of an episode.
"""
from collections import Counter
from hashlib import sha256
import gzip
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

from rua_r06.reconcile import check,lines
from rua_r06.session_cost import measure
from rua_r06.quarantine import audit_tail
from rua_r06.latest_review import review
from rua_r07c.history_audit import audit as history
from rua_r07c.physical import physical
from rua_r08.goals import audit as goals


def digest(p):
    h=sha256()
    with p.open('rb') as f:
        for buf in iter(lambda:f.read(1<<20),b''):h.update(buf)
    return h.hexdigest()


def stream(root,ev):
    """Validate the actual SSE, not just the locally reconstructed reply."""
    check(len([e for e in ev if e['kind']=='stream_send'])==len(list(root.glob('*.sse'))),'stream coverage')
    return completed_streams(root,ev)


def completed_streams(root,ev):
    runs=[]
    first={x['turn']:x for x in ev if x['kind']=='stream_send'}
    pre={x['turn']:x for x in ev if x['kind']=='preflight'}
    done=[x for x in ev if x['kind']=='stream_end']
    check(len(done)==len(first)==len(pre),'streams')
    for i,row in enumerate(done,1):
        check(row['turn']==i and pre[i]['wall_ns']<=first[i]['send_ns']<=row['first_token_ns']<=
              row['completed_ns']<=row['collected_ns'],'timing')
        from .raw_stream import reconstruct
        result=reconstruct(root/f'{i}.sse',root/f'{i}.response',row)
        pending=result['choices'][0]['message'].get('tool_calls',[])
        runs.append(dict(turn=i,response=result['id'],finish=row['finish'],
                         first_ms=(row['first_token_ns']-first[i]['send_ns'])/1e6,
                         stream_ms=(row['completed_ns']-first[i]['send_ns'])/1e6,
                         collect_ms=(row['collected_ns']-row['completed_ns'])/1e6,
                         tools=[x['function']['name'] for x in pending]))
    return runs


def owners(ev,run,root=None,*,notebook=None):
    calls={}
    statuses=Counter()
    invalid=[]
    statements=[]
    current=None
    pending=None
    sealed=None
    charged=False
    for x in ev:
        k=x['kind']
        if k=='preflight':
            check(pending is None and (current is None or (sealed is not None and charged)),'unsealed prior turn')
            current=x['turn']
            sealed=None
            charged=False
            source={}
            committed=[]
            if root is not None:
                response=json.loads((root/f'{current}.response').read_bytes())
                raw=response['choices'][0]['message'].get('tool_calls') or []
                source={q['id']:q['function'] for q in raw}
                check(len(raw)==len(source),'duplicate source call')
        if k=='charge':
            check(x['turn']==current and sealed is not None and not charged,'meter before seal')
            charged=True
        if k=='stream_end':
            check(x['turn']==current and sealed is None,'unrelated stream')
            sealed=x['completed_ns']
            for s in statements:
                if s['turn']==current:
                    s['ms_before_done']=(sealed-s['ns'])/1e6
        if k=='stream_cell' and x['phase']=='statement':
            statements.append(dict(turn=current,ns=x['host_ns'],outcome=x['outcome'],
                                    prefix=x['prefix'],ms_before_done=None))
        if k=='runtime_call':
            c=x['cid']
            check(x['run']==run and c,'ownership identity')
            if x['stage']=='committed':
                check(c not in calls and pending is None,'ownership')
                child=x['origin']=='notebook'
                if child:
                    check(notebook is not None and c in notebook,'missing notebook evidence')
                    rpc=notebook[c]
                    check(rpc['turn']==current and rpc['host_ns']<=x['host_ns'] and
                          rpc['tool']==x['tool'] and rpc['parent'] in source and
                          source[rpc['parent']]['name']=='workspace','component binding')
                    args=json.dumps(rpc['args'],sort_keys=True,allow_nan=False).encode()
                    check(sha256(args).hexdigest()==x['args_sha'],'changed child arguments')
                    if rpc['live']:
                        check(not charged and sealed is None,'false early commit')
                if not child or not rpc['live']:
                    check(sealed and charged and x['host_ns']>=sealed,'ownership before receipt')
                if root is not None and not child:
                    check(c in source and list(source)[len(committed)]==c,'wrong turn or reordered')
                    fn=source[c]
                    if x['tool']!='invalid_batch':
                        expected=json.dumps(json.loads(fn['arguments']),sort_keys=True,allow_nan=False).encode()
                        check(x['tool']==fn['name'] and sha256(expected).hexdigest()==x['args_sha'],'mutated intent')
                    committed.append(c)
                pending=c
                calls[c]=x
                if x['tool']=='invalid_batch':invalid.append(current)
            else:
                check(pending==c and x['stage'] in ('returned','unknown'),'return identity')
                check(x['host_ns']>=calls[c]['host_ns'],'return before commit')
                pending=None
                statuses[x.get('receipt',x['stage'])]+=1
    check(pending is None and (current is None or charged),'incomplete owner')
    return dict(invocations=len(calls),origins=Counter(x['origin'] for x in calls.values()),
                returned=statuses,invalid_batch_turns=sorted(set(invalid)),statements=statements)


def motion(root,ev,clock):
    rows=[]
    folder=root/'r07-opinion'
    for t in sorted(folder.glob('*.wire')):
        n=t.stem
        src=json.loads((folder/f'candidate-{n}.json').read_bytes())
        image=src['source']
        step=image['step']
        check(src['wire']==digest(t) and src['response_sha']==digest(folder/f'{n}.response'),'motion wire')
        res=json.loads((folder/f'{n}.response').read_bytes())
        usage=res['usage']
        check(usage['prompt_tokens']==src['audit']['expected'] and usage['total_tokens']==src['spent'],'side cost')
        a,=[e for e in ev if e['kind']=='auto_opinion' and e['call_id']==src['call_id'] and e['task']==src['task']]
        check(a['source']==image and image['run']==root.name and image['evidence']=='sha256:'+digest(
              root/f"r05-frame-{step}.npz"),'motion evidence')
        cap=image['capture_ns']
        pub,=[c['ns'] for c in clock if c['kind']=='publish' and c['step']==step]
        check(cap<=pub<=image['received_ns']<=src['send_ns']<=src['response_ns']<=src['ready_ns'],'motion order')
        w,=[x for x in ev if x['kind']=='latest_window' and x['call_id']==a['call_id']]
        issued,=[x for x in ev if x['kind']=='dispatch' and x['execution']==w['execution']]
        controls=[c['ns'] for c in clock if c['kind']=='input' and w['start']<c['step']<=w['end']]
        last=max(c['ns'] for c in clock if c['kind']=='sample' and w['start']<c['step']<=w['end'])
        check(issued['wall_ns']<=min(controls) and min(controls)<=cap<=last+max(0,w['returned_ns']-last),'control ordering')
        deliveries=[]
        for e in ev:
            if e['kind']!='draft_receipt' or e['reference']!=a['reference']:continue
            turn,=[y for y in ev if y['kind']=='preflight' and y['wire']==e['wire']]
            messages=json.loads((root/f"{turn['turn']}.wire").read_bytes())['messages']
            opinion=res['choices'][0]['message']['content']
            projected,=[s['content'] for s in messages if s['role']=='user' and
                        str(s['content']).startswith('Historical review from this task.')]
            packet=json.loads(projected[projected.index('{'):])
            check(e['included'] and e['answered'] and e['task']==a['task'] and
                  src['ready_ns']<=turn['wall_ns']<=e['wall_ns'] and
                  packet['evidence']==image['evidence'] and packet['text']==opinion,'projection')
            deliveries.append(turn['turn'])
        rows.append(dict(request=n,source_step=step,opinion=res['choices'][0]['message']['content'],
             send_ns=src['send_ns'],ready_ns=src['ready_ns'],capture_ns=cap,publish_ns=pub,
             dispatch_ns=issued['wall_ns'],first_control_ns=min(controls),last_control_sample_ns=last,
             motion_return_ns=w['returned_ns'],step_range=[w['start'],w['end']],
             inputs_while_pending=sum(src['send_ns']<c<src['response_ns'] for c in controls),
             ready_minus_last_sample_ms=(src['ready_ns']-last)/1e6,
             delivered_to_turn=deliveries,usage=usage))
    return rows


def export(root,other,out,pivots):
    files=sorted(p for p in root.rglob('*') if p.is_file())+other
    def name(p):return p.relative_to(root.parent).as_posix()
    manifest={name(p):digest(p) for p in files}
    check(len(files)==len(manifest),'file identity')
    (out/'originals.sha256').write_text(''.join(f'{v}  {k}\n' for k,v in manifest.items()))
    # Each .wire may contain many images already in earlier requests. The full
    # originals and their hashes stay local. Preserve the actual pivotal wires.
    selected=[p for p in files if p in other or p.parent.name=='r07-opinion'
            or p.suffix in {'.response','.sse','.xml'} or p in pivots
            or (p.parent==root and p.suffix in ('.jsonl','.json'))
            or name(p).endswith(('/control/audit.jsonl','/evaluation/a11.jsonl','/evaluation/trace.jsonl'))]
    archive=out/'evidence.tar.xz'
    with tarfile.open(archive,'x:xz',preset=5) as t:
        for p in selected:
            b=p.read_bytes()
            info=tarfile.TarInfo(name(p))
            info.size=len(b)
            t.addfile(info,io.BytesIO(b))
    with tarfile.open(archive) as t:
        back={m.name:sha256(t.extractfile(m).read()).hexdigest() for m in t}
    check(back=={name(p):manifest[name(p)] for p in selected},'portable evidence')
    return dict(locally_preserved=len(files),original_bytes=sum(p.stat().st_size for p in files),
                exported=len(selected),archive_bytes=archive.stat().st_size,sha256=digest(archive),
                pivotal_wires=sorted(p.name for p in pivots if p.suffix=='.wire'),raw_path=str(root.resolve()))


def audit(tag,write=False):
    check(__debug__ and re.fullmatch(r'SF[0-9]+',tag),'id or assertions')
    call='R08'+tag
    job=Path('runs/r08-jobs')/call
    check(subprocess.run(['systemctl','--user','is-active','--quiet','evorua-'+call]).returncode==3,'not exited')
    root=Path('runs')/Path((job/'log').read_text().splitlines()[0]).name
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','no sealed end')
    ops=lines(root/'control/audit.jsonl')
    raw=lines(root/'clock.jsonl')
    cost=measure(root)
    stages=stream(root,ev)
    notebook=None
    if any(x['kind']=='notebook_menu' for x in ev):
        from .notebook_audit import bind
        notebook,programs=bind(root,ev,ops,raw,job,cost['unknown'])
    owned=owners(ev,root.name,root,notebook=notebook)
    side=motion(root,ev,raw)
    by={}
    for name in ('loads','loads-21'):
        with gzip.open(root/f'evaluation/{name}.jsonl.gz') as f:
            rows=[json.loads(x) for x in f]
        check(len(rows)==ops[-1]['end']*25 and all(int(x['target'])==(19 if name=='loads' else 21)
              and abs(x['post_s']-(i+1)*.002)<1e-8 for i,x in enumerate(rows)),'load coverage')
        by[name]=len(rows)
    main=cost['main']
    usage=dict(requests=len(side)+main['requests'],total=main['total']+sum(
        x['usage']['total_tokens'] for x in side),generated=main['generated']+sum(
        x['usage']['completion_tokens'] for x in side),stream_s=sum(x['stream_ms'] for x in stages)/1000,
        collector_s=sum(x['collect_ms'] for x in stages)/1000,
        gpu_peak_board_MiB=max(int(line.split(',')[1].split()[0]) for line in
                         (job/'gpu.csv').read_text().splitlines()[1:] if 'MiB' in line))
    data=dict(cost=cost,combined=usage,streams=stages,owner=owned,opinion=side,loads=by,
              latest=review(root),history=history(root))
    if notebook is not None:
        data['notebook']=programs
    if cost['unknown']:data['quarantine']=audit_tail(ev,ops)
    elif json.loads(Path('runs/g-attempt-'+call).read_bytes())['scene']=='R07W':data['physical']=physical(root)
    else:data['physical']=goals(root)
    if write:
        dest=Path('rua_r08f')/tag[1:]
        dest.mkdir()
        pivots={root/f"{i}.wire" for i in {1,len(stages),*[v for c in side for v in c['delivered_to_turn']],
               *[s['turn'] for s in stages if 'workspace' in s['tools']],
               *[i for r in data['latest']['rows'] if 'first_exposure' in r and
                 any(c['source_step']==r['first_exposure']['step'] for c in side)
                 for i in [r['first_exposure']['first_wire']] if i]}}
        other=[Path('runs/g-attempt-'+call),job/'log',job/'gpu.csv',Path('runs/r08-memory/'+tag+'.jsonl'),
               Path('runs/'+call+'-launch.log')]
        if notebook is not None:
            other.extend(job/k for k in ('code','invocation','start','end','exit'))
            if programs['interruption']:
                other.append(job/'researcher-stop.json')
        data['archive']=export(root,other,dest,pivots)
        for k in ('history','latest','streams'):
            (dest/(k+'.json')).write_text(json.dumps(data.pop(k),allow_nan=False,indent=2)+'\n')
        (dest/'report.json').write_text(json.dumps(data,allow_nan=False,indent=2)+'\n')
    print(json.dumps(dict(aggregate=usage,status=ev[-1]['unknown'],steps=ops[-1]['end'],
              owner=owned,archive=data.get('archive'),side=side),indent=2))


if __name__=='__main__':
    audit(sys.argv[1],'--export' in sys.argv[2:])
