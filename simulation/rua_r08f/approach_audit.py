"""Independent, sealed-record analysis, never a policy import or action replay."""
import json
import sys
from pathlib import Path
from time import monotonic
from hashlib import sha256
import numpy as np
from .episode_check import run_dir, digest, lines, check
from .free_osc import robot, cloud_tree, sweep, visible, free
from r01_b4_tracking import compare

CORE = ['S015','SF024','SF034','SF061','SF063','SF068']


def one(it):
    val,=it
    return val


def source(tag):
    root=run_dir(tag)
    f=(Path('rua_r08f')/tag[1:] if tag.startswith('SF') else
       Path('rua_r08/results')/('R08'+tag))
    manifest={k:v for v,k in (s.split('  ',1) for s in (f/'originals.sha256').read_text().splitlines())}
    def verified(name):
        path=root/name
        check(digest(path)==manifest[str(path.relative_to('runs'))],name)
        return path
    ev=lines(verified(one(root.glob('?'*32+'.jsonl')).name))
    check(ev[-1]['kind']=='end','end')
    check(json.loads(verified('re_window.json').read_bytes())['directed_empty'],'controller')
    move=next(e for e in ev if e['kind']=='dispatch')
    ex=one(e for e in ev if e['id']==move['execution'])
    cid=one(e for e in ev if e['id']==ex['decision'])['intent']['call_id']
    req=one(e for e in ev if e['kind']=='workspace_request' and e['call_id']==cid)
    ref=req['args']['ref']
    link=one(e for e in ev if e['kind']=='goal_resolution' and e['cid']==cid)
    plan=one(e for e in ev if e['kind']=='workspace_plan' and e['record']['ref']==ref)
    record=plan['record']
    recorded=record['prediction']
    snap=next(e for e in reversed(ev[:ev.index(plan)]) if e['kind']=='sample')
    check(req['tool']=='execute_plan' and link['mode']=='OSC goal only' and link['ref']==ref and
          link['resolved']==move['cmd']==recorded['target'] and
          snap['state']['steps']==10 and snap['state']['contact_checks']['empty'] and
          snap['snapshot_id']==record['snapshot'] and
          snap['state']['id']==record['state']==req['state_id'],'observed target')
    wire=next(e for e in reversed(ev[:ev.index(req)]) if e['kind']=='preflight')
    path=verified(str(wire['turn'])+'.wire')
    check(digest(path)==wire['wire'] and any(e['kind']=='delivery' and e['wire']==wire['wire']
          and e['accepted_response'] for e in ev),'undelivered wire')
    answer=json.loads(verified(str(wire['turn'])+'.response').read_bytes())
    use=one(t for t in answer['choices'][0]['message']['tool_calls'] if t['id']==cid)
    check(use['function']['name']=='execute_plan' and json.loads(use['function']['arguments'])==req['args'],'intent')
    seen=[]
    for m in json.loads(path.read_bytes())['messages']:
        if m['role']!='tool':continue
        try:value=json.loads(m['content'])
        except (ValueError,TypeError):continue
        if type(value)==dict and value.get('ref')==ref and value.get('prediction')==recorded:
            seen.append(m['tool_call_id'])
    raw=verified('source.xml').read_bytes()
    with np.load(verified(str(snap['source_index'])+'.npz'),allow_pickle=False) as inputs:
        data=visible(inputs)
        imhash=sha256(b''.join(data[c+'_z'].tobytes() for c in ('agentview','robot0_eye_in_hand'))).hexdigest()
    return dict(tag=tag,source=root.name,ex=ex['id'],verified=verified,
                raw=raw,data=data,ik=np.array(plan['joints']),ref=ref,
                turn=wire['turn'],observed_peak_calls=seen,pred=recorded,depth=imhash)


def forecast(row):
    p,raw=row['data'],row['raw']
    start=monotonic()
    q=np.r_[p['arm_q'],p['jaw']]
    check(np.array_equal(row['ik'][0],q[:7]),'start')
    pred=row['pred']
    result=free(raw,q,p['dq'],p['eef'],p['quat'],pred['target'])
    t=monotonic()
    ik=np.column_stack([row['ik'],np.tile(p['jaw'],(len(row['ik']),1))])
    sweep_report={}
    for centered in (False,True):
        s=robot(raw,q)
        tree=cloud_tree(s,p,centered)
        sweep_report['center' if centered else 'legacy']=dict(
            points=tree.n,ik=sweep(s,tree,ik),osc=sweep(s,tree,result['q']))
    out={k:row[k] for k in ('tag','source','ex','ref','turn','depth','observed_peak_calls')}
    out.update(goal=pred['target'],peak=pred['peak'],end=pred['end'],
        sampled_spans=pred.get('overlap_location',{}).get('finger'),
        sweep=sweep_report,scratch_integrations=len(result['xyz'])-1,
        scratch_converged=result['converged'],body_s=t-start,compare_s=monotonic()-t)
    return result,out


def measured(row,result,out):
    file=row['verified']
    op=lines(file('evaluation/boundary.jsonl'))[1]
    ctrl=lines(file('control/audit.jsonl'))[1]
    check(op['receipt']['execution']==row['ex'] and op['cmd']==out['goal'] and
          op['action']=='move' and op['start']==10 and op['receipt']==ctrl['receipt'],'worker')
    samples=[]
    with file('evaluation/a11.jsonl').open() as fh:
        for e in map(json.loads,fh):
            if e['key'][0]==row['ex']:
                samples.append(e)
                if e['terminal']:break
    n=25*(op['end']-op['start'])
    check(len(samples)==n+1 and all(e['index']==[i//25+1,i%25+1] and
        abs(e['time']-(op['start']*.05+i*.002))<1e-8 for i,e in enumerate(samples[:-1]))
        and samples[-1]['terminal'] and samples[-1]['index']==[n//25,26],'times')
    contact=[(k,s) for k,s in enumerate(samples) if s['fingers']]
    until=contact[0][0] if contact else n
    paths=np.array([e['tcp'] for e in samples])
    length=min(len(result['xyz']),until+1)
    diff=1000*np.linalg.norm(paths[:length]-result['xyz'][:length],axis=1)
    direct=np.array([row['data']['eef'],row['pred']['target']['xyz']])
    maxdev=compare(direct,paths[:length])['max_cross_track']*1000
    out['measurements']=dict(contacts=len(contact),first_contact=(
        dict(index=contact[0][1]['index'],fingers=contact[0][1]['fingers'],
             xyz=contact[0][1]['tcp']) if contact else None),
        worker=op['receipt']['status'],error=op['error'],flags=len(op['errors']),
        samples=n,matched_samples=length,until_contact_index=until,
        same_clock_max_tcp_mm=float(diff.max()),straight_max_cross_track_mm=float(maxdev))
    return out


def audit(tags):
    rows=[]
    for tag in tags:
        row=source(tag)
        result,out=forecast(row)
        rows.append(measured(row,result,out))
    return dict(rows=rows,scratch_integrations=sum(e['scratch_integrations'] for e in rows),
                scope='Retrospective frozen first segment only. Clock matched through first contact or shorter path, inclusive. Bodies from worker reports for independent diagnosis only. Unknown remains unknown. Neither collision prediction nor success rate.')


if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1:] or CORE),indent=1,allow_nan=False))
