"""F272. Finish the public sensor pass before opening isolated physics."""
from pathlib import Path
from hashlib import sha256
from io import BytesIO
import gzip
import json
import numpy as np
from PIL import Image

from .gap_audit import records
from .episode_check import check
from .optical_grip import measure
from .packet import depth


def goals(get):
    # Bind the original chosen preview to its exact public patch. A direct
    # execute_robot_action does not inherit some earlier chosen object.
    history=json.loads(get('events.json'))['calls']
    trace=[json.loads(r) for r in get('runtime.jsonl').splitlines()]
    requests={r['cid']:r['args'] for r in trace if r['event']=='program_component'}
    observations={}
    plans={}
    source=None
    active={}
    for call in history:
        for child in call['result'].get('components',[]):
            name=child['tool']
            args=requests[child['id']]
            v=child['result']
            if name=='get_robot_snapshot' and v.get('snapshot_id'):
                observations[v['snapshot_id']]=v['surfaces']
            if name=='prepare_grasp_preview':
                for plan in v.get('options',[]):
                    key=args['snapshot_id'],args['view'],args['index']
                    plans[plan['preview_id']]=key
            if not v.get('attempt_id'):continue
            op=v['operation_number']
            if name=='execute_grasp_attempt':
                sid,cam,j=plans[args['preview_id']]
                check(sid==v['observation_before'],'superseded reference')
                patch=observations[sid][cam][j]
                check(patch['rgb']==json.loads(get(sid+'.surfaces.json'))[cam][j]['rgb'],'appearance')
                source=dict(snapshot=sid,camera=cam,index=j,rgb=patch['rgb'])
            if name not in ('place_on_support','execute_grasp_attempt'):
                source=None
            active[op]=(v['attempt_id'],source)
            if name=='place_on_support' and v.get('status')=='completed':
                source=None
    return active


def observations(tag):
    report,d,get=records(tag)
    active=goals(get)
    files=list((d/'feedback').glob('*/source.json'))
    manifest=(Path(__file__).parent/('OF'+tag)/'originals.sha256')
    check(sum('/feedback/' in s and s.endswith('/source.json') for s in manifest.read_text().splitlines())
          ==len(files),'packet count')
    outputs=[]
    for f in files:
        sid=f.parent.name
        def raw(name):return get(f'feedback/{sid}/{name}')
        meta=json.loads(raw('source.json'))
        pub=meta['public']
        op=pub['operation']
        attempt,anchor=active[op]
        check(attempt==pub['attempt_id'] and meta['run']==d.name and sid==pub['evidence_id'],'sample binding')
        for name,view in meta['views'].items():
            img=raw(name+'.png')
            npz=raw(name+'.npz')
            check(sha256(img).hexdigest()==view['png_sha256'] and
                  sha256(npz).hexdigest()==view['packet_sha256'],'changed observation')
            with np.load(BytesIO(npz),allow_pickle=False) as pkt:
                frame=np.array(Image.open(BytesIO(img))),depth(pkt),pkt['T_base_camera']
                val=measure(anchor['rgb'] if anchor else None,frame,pkt['K'],
                            np.array(meta['T_base_tcp']),pub['slider_mm']/1000)
            old=view['gap']
            outputs.append(dict(id=sid,operation=op,at=pub['sim_s'],phase=pub['phase'],
                    camera=name,anchor=anchor,**val,
                    inside_delta_from_unrounded=val['inside']-old['visible_inside']))
    outputs.sort(key=lambda r:(r['at'],r['camera'],r['id']))
    return report['run'],outputs


def verdicts(tag,rows):
    _,d,get=records(tag)
    # Only the recorded contacts at the same *pre-step* instant. Never sum
    # impulse or force, and never attribute a touched object to the visual key.
    wanted={round(r['at']*1000) for r in rows}
    contacts={}
    with gzip.open(BytesIO(get('solve.jsonl.gz'))) as f:
        for line in f:
            v=json.loads(line)
            k=round(v['solve_s']*1000)
            if k not in wanted:continue
            check(abs(k*.001-v['solve_s'])<1e-8 and v['run']==d.name,'time')
            pads={tuple(c['body']) for c in v['contacts'] if c['role']=='hand'}
            table=any(c['role']=='table' for c in v['contacts'])
            other=any(c['role']=='other' for c in v['contacts'])
            rec=contacts.setdefault(k,{})
            check(v['target'] not in rec,'duplicate')
            rec[v['target']]=(len(pads),table,other)
    check(wanted==contacts.keys() and all(len(v)==2 for v in contacts.values()),'synchronization')
    for r in rows:
        counts=contacts[round(r['at']*1000)].values()
        r['audit_only']=('two_sides_off_table' if any(n>=2 and not table and not other
               for n,table,other in counts) else 'other_pad' if any(n for n,_,_ in counts) else 'no_pad')


def interval(x):
    v=[a for a in x if a is not None]
    return [min(v),float(np.median(v)),max(v)] if v else None


def report(tag):
    run,rows=observations(tag)
    sensor_digest=sha256(json.dumps(rows,sort_keys=True,allow_nan=False).encode()).hexdigest()
    verdicts(tag,rows)
    stats=[]
    for camera,contact in sorted(set((r['camera'],r['audit_only'])for r in rows)):
        group=[r for r in rows if r['camera']==camera and r['audit_only']==contact]
        ref=[r for r in group if r['anchor']]
        cos=[r['chroma_cosine']for r in ref if r['chroma_cosine'] is not None]
        stats.append(dict(camera=camera,audit=contact,n=len(group),mapped=len(ref),
            visible=sum(r['inside']>0 for r in group),hue_rows=len(cos),
            slider_mm=interval([r['stroke_mm'] for r in group]),hue=interval(cos),
            visible_height_mm=interval([r['median_surface_height_mm']for r in group])))
    return dict(tag=tag,run=run,sensor_digest=sensor_digest,views=len(rows),
            unique_samples=len(set(r['id'] for r in rows)),summary=stats,
            quantized_count_changes=sum(r['inside_delta_from_unrounded']!=0 for r in rows),
            rows=rows)


if __name__=='__main__':
    print(json.dumps(dict(runs=[report(t) for t in ('240','250','271','278')],
        scope='Hindsight comparison only. Median appearance and geometry are not object identity, load, permission or grasp success. D415 and D435 coverage differs. Intervals min, median and max.'),allow_nan=False,indent=1))
