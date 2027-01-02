"""F288. Compare actual contacts and archived Panda preview evidence offline."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from .approach_review import sealed,check,lines,run_dir
from .free_osc import mj,visible,free,robot,cloud_tree,sweep
from .pad_projection import project,describe
from r01_a11_guard import SIDE,PAD


def closure(op,samples):
    check(op['receipt']['status']=='segment_finished' and not op['error'],'closure')
    group=[v for v in samples if v['key'][0]==op['receipt']['execution']]
    x=group[-1]
    check(x['terminal'] and len(group)==(op['end']-op['start'])*25+1
          and abs(.05*op['end']-x['time'])<1e-8,'incomplete closure')
    unit=np.subtract(x['pads'][1],x['pads'][0])
    unit=unit/np.linalg.norm(unit)
    contacts=[]
    for g,h,b,c,gap,p,n,slot in x['pairs']:
        if b not in SIDE and c not in SIDE:continue
        n=np.array(n)
        if b not in SIDE:g,h,b,c,n=h,g,c,b,-n
        j=SIDE[b]
        check(c not in SIDE and g in (PAD[j],PAD[j]-1),'contact identity')
        contacts.append(dict(side=j,object_body=c,geom=g,pad=g==PAD[j],
                       normal_towards_other=float(n@unit*(1-2*j)),normal_z=float(n[2]),
                       height_mm=1000*p[2],active=slot>=0,dist_mm=1000*gap))
    def engaged(v):
        touched={k for pair in v['pairs'] if pair[7]>=0 for k in pair[:2]}
        return set(PAD)<=touched
    return dict(start=op['start'],end=op['end'],closure_samples=len(group),
        both_pad_samples=sum(map(engaged,group)),both_pads_at_end=engaged(x),
        final_tcp=x['tcp'],final_pad_centers=x['pads'],final_contacts=contacts,facts=x['facts'])


def source(tag):
    root=run_dir(tag)
    fixed=sealed(root,Path('rua_r08f')/tag[1:])
    ev=lines(fixed(next(root.glob('?'*32+'.jsonl')).name))
    check(ev[-1]['kind']=='end','unsealed')
    ops=lines(fixed('control/audit.jsonl'))
    samples=lines(fixed('evaluation/a11.jsonl'))
    check([u['receipt'] for u in ops]==[v['receipt'] for v in lines(fixed('evaluation/boundary.jsonl'))],
          'receipt mismatch')
    out=dict(tag=tag,run=root.name,unknown=ev[-1].get('unknown'),
             closures=[closure(o,samples) for o in ops if o['action']=='close'])
    return out,fixed,ev,ops


def wire(fixed,ev,turn):
    raw=fixed(str(turn)+'.wire').read_bytes()
    e,=[v for v in ev if v['kind']=='preflight' and v['turn']==turn]
    check(sha256(raw).hexdigest()==e['wire'],'wire mismatch')
    last=next(m for m in reversed(json.loads(raw)['messages']) if m['role']=='tool')
    return json.loads(last['content'])['output']['result']


def views(fixed,ev,ops):
    from r03g2_sweep import pixel_clouds
    raw=fixed('source.xml').read_bytes()
    rows=[]
    for turn,ref in ((9,'p2'),(10,'p3')):
        sent=wire(fixed,ev,turn)
        rec,=[x for x in ev if x['kind']=='workspace_plan' and x['record']['ref']==ref]
        r=rec['record']
        check(all(sent[k]==v for k,v in r.items()),'changed preview')
        obs,=[e for e in ev if e['kind']=='sample' and e['snapshot_id']==r['snapshot']]
        check(obs['state']['id']==r['state'] and obs['state']['steps']==34,'stale')
        with np.load(fixed(str(obs['source_index'])+'.npz'),allow_pickle=False) as z:
            for k,h in obs['hashes'].items():check(sha256(z[k].tobytes()).hexdigest()==h,'camera')
            w=visible(z)
        q=np.r_[w['arm_q'],w['jaw']]
        s=robot(raw,q)
        view=pixel_clouds(s,w)
        tree=cloud_tree(s,w)
        target=r['prediction']['target']
        s.d.qpos[:7]=rec['joints'][-1]
        mj.mj_fwdPosition(s.m,s.d)
        nominal=project(s,view)
        path=free(raw,q,w['dq'],w['eef'],w['quat'],target)
        hits=sweep(s,tree,path['q'])
        from .approach import describe as old
        check(old(path,hits)==sent['unloaded_direct_osc'],'forecast mismatch')
        realized=project(s,view)
        rows.append(dict(turn=turn,ref=ref,selected=target==ops[2]['cmd'],
            observation=obs['snapshot_id'],request=r['args'],old_estimate=sent['unloaded_direct_osc'],
            gap_count=r['prediction']['aperture']['visible_samples'],
            nominal=nominal,forecast=realized,proposed_public=describe(realized)))
    check(rows[0]['observation']==rows[1]['observation'] and
          [v['selected'] for v in rows]==[False,True],'selection')
    after=wire(fixed,ev,12)
    check(after['execution']==ops[3]['receipt']['execution'] and after['status']=='motion_completed'
          and after['body']['steps']==61,'closure exposure')
    return dict(previews=rows,closure_feedback=after['body']['contact_checks'],
                actual_gap_m=after['body']['gap_m'],subsequent_receipt=ops[4]['receipt'])


if __name__=='__main__':
    check(__debug__,'assertions required')
    group=[]
    for tag in ('SF261','SF266','SF270','SF286'):
        row,f,e,a=source(tag)
        group.append(row)
    print(json.dumps(dict(cases=group,**views(f,e,a),scope='Retrospective. Matched preview input only. '
          'Two contacts do not prove useful opposition. No action, classification or reconstructed lift.'),
          allow_nan=False,indent=1))
