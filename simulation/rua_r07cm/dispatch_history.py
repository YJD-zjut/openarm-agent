"""Post-exit Panda gallery and motion review. No inference or simulator replay.

Use archive bytes instead of a live model's answer or offline policy replay.
Check pixels, available task-specific windows and the original action times.
"""
from io import BytesIO
import json
import sys
from collections import Counter

import numpy as np
from PIL import Image

from rua_r07m.panda import one, main_wires, opposed, signal, canonical, chain
from rua_r07bm.cross import sha, save, rows
from .panda_region import originals
from .flash import images


def inputs(raw, turns):
    """For each accepted original request, record the actual image contents."""
    seen={}
    for n,t in turns.items():
        payload=json.loads(raw[f'{n}.wire'])
        schema=one(x['function'] for x in payload['tools'] if x['function']['name']=='sensor_history')
        assert {'step','overview','from_step','through_step'}<=set(schema['parameters']['properties'])
        seen[n]=[(text,sha(png),sha(pixels.tobytes()),pixels) for text,png,pixels in images(payload)]
        assert len(seen[n])==t['images'] and all(q[3].shape==(384,384,3) for q in seen[n])
    return seen


def gallery(g, args, records, raw, src, observed, answers, turns, run):
    """Reconstruct each actual delivered raster, independent of gallery.py."""
    k=g['call_id']
    camera=args.get('overview','agentview')
    assert camera==g['camera'] and g['run']==run
    grid=g['grid']
    cols=grid['columns']
    rows=grid['rows']
    w,h=grid['tile_wh']
    keys=sorted(n for n,r in src.items() if r['publish_ns']<=g['started_ns']
                and args.get('from_step',1)<=n<=args.get('through_step',n))
    assert keys==grid['steps']==[s['key'] for s in g['sources']]
    assert rows==(len(keys)+cols-1)//cols and cols==int(np.ceil(np.sqrt(len(keys))))
    labels=args.get('step_labels',False)
    assert w==h==384//cols and type(labels) is bool
    visible=[n for n,pics in observed.items() if any(s==grid['image_sha256'] for _,s,_,_ in pics)]
    accepted=[n for n in visible if turns[n]['preflight_ns']>=g['ready_ns']]
    report=dict(raster=grid['image_sha256'],consumer=g['consumer'],camera=camera,steps=keys,
                size=[w,h],accepted_after=accepted,prior=[n for n in visible if n not in accepted],
                pixels=[],unknown_origins=[],request_ns=g['started_ns'],ready_ns=g['ready_ns'])
    report['step_labels']=labels
    art=np.full((384,384,3),64,dtype=np.uint8)
    if labels:
        # Use the exact delivered glyphs. Still require the original tile hash
        # and independently compare all camera pixels beyond the overlay.
        assert accepted, 'labeled gallery not available in accepted input'
        delivered=next(p for _,hx,_,p in observed[accepted[0]] if hx==grid['image_sha256'])
    for i, item in enumerate(g['sources']):
        n=item['key']
        r=src[n]
        pkt=raw[f'r05-frame-{n}.npz']
        assert r['evidence']==item['evidence']=='sha256:'+sha(pkt)
        assert r['capture_field_ns']==item['capture_ns'] and r['sim_s']==item['sim_s']
        assert r['publish_ns']<=g['started_ns']<=g['ready_ns']
        with np.load(BytesIO(pkt),allow_pickle=False) as sample:
            tile=np.array(Image.fromarray(sample[camera]).resize((w,h),Image.Resampling.BOX))
        v,u=divmod(i,cols)
        if labels:
            a=min(h,max(12,int(.16*h))+1)
            b=min(w,max(28,int(.45*w))+1)
            tile[:a,:b]=delivered[v*h:v*h+a,u*w:u*w+b]
        assert sha(tile.tobytes())==item['tile_sha256']
        art[v*h:(v+1)*h,u*w:(u+1)*w]=tile
        if item['producer'] is None:
            report['unknown_origins'].append(n)
        else:
            assert records[n]['call']==item['producer']['call_id'] and records[n]['task']==item['producer']['task']
        if camera=='agentview':
            x,y=np.rint((np.asarray(r['check']['uv'])+.5)*w/384-.5).astype(int)
            assert 1<=x<w-1 and 1<=y<h-1
            report['pixels'].append(dict(step=n,cell=[int(u),int(v)],full7=r['check']['median_rgb'],
                 depth_consistent=r['check']['within_sphere_n'],thumbnail3=np.median(
                 tile[y-1:y+2,x-1:x+2],axis=(0,1)).tolist(),pixel_xy=[int(u*w+x),int(v*h+y)]))
    for n in accepted:
        pics=[(txt,p) for txt,hx,_,p in observed[n] if hx==grid['image_sha256']]
        assert any(str(keys) in txt and np.array_equal(p,art) for txt,p in pics)
    if k in answers:
        echo=answers[k]
        assert json.loads(echo[1])['image_sha256']==grid['image_sha256']
        report['echo_turn']=echo[0]
    return report


def trace(ev, ops, raw, clock, turns, calls, frames, unknown, *, inspect_zero=False):
    """Audit all physical segments, including a quarantined last one."""
    phys=rows(raw['evaluation/a11.jsonl'])
    src={e['step']:e for e in clock if e['kind']=='input'}
    records={}
    summary=[]
    assert [e['execution'] for e in ev['dispatch']]==[q['receipt']['execution'] for q in ops[1:]]
    assert [e['execution'] for e in ev['boundary']]==[q['receipt']['execution'] for q in (ops[1:-1] if unknown else ops[1:])]
    offset=ops[0]['scans']+1
    bx=lambda r:r['objects']['19']
    for j,(o,d) in enumerate(zip(ops[1:],ev['dispatch'],strict=True)):
        ek=d['execution']
        win=one(w for w in ev['latest_window'] if w['execution']==ek)
        decision=one(i['decision'] for i in ev['execution'] if i['id']==ek)
        intent=one(i for i in ev['decision'] if i['id']==decision)
        a=one(i for i in ev['authorized'] if i['decision']==decision)
        call=intent['intent']['call_id']
        t=calls[call]['turn']
        assert o['cmd']==d['cmd'] and call==win['call_id'] and intent['source']=='self'
        assert turns[t]['accepted_ns']<=win['started_ns']<=a['wall_ns']<=d['wall_ns']<=win['returned_ns']
        if inspect_zero and o['end']==o['start']:
            # At a zero-step boundary no interpolator input belongs to this call.
            # The adjacent input rows belong to two *other* actions.
            assert o['receipt']['steps']==o['scans']==0 and o['receipt']['status']=='segment_finished'
            assert not win['seen'] and not win['stages'] and not win['projected']
            first=last=None
        else:
            first=src[o['start']+1]['ns']
            last=src[o['end']]['ns']
            assert d['wall_ns']<=first<=last<=win['returned_ns']
        if o['receipt']['status']!='unknown':
            bound=one(b for b in ev['boundary'] if b['execution']==ek)
            assert bound['proof']['command_hash']==canonical(d['cmd']) and bound['proof']['audit_hash']==canonical(o)
            assert (d['wall_ns'] if last is None else last)<=bound['wall_ns']<=win['returned_ns']
        else:
            assert unknown and o is ops[-1] and not o['receipt']['stop_confirmed']
        stamps=phys[offset:offset+o['scans']+1]
        offset+=len(stamps)
        assert all(s['key'][0]==ek for s in stamps)
        free=[s for s in stamps if opposed(s) and not bx(s)['links'] and bx(s)['clearance']>0]
        covered=sorted(n for n in frames if o['start']<n<=o['end'])
        assert covered==win['seen']
        prepared=[stage['step'] for stage in win['stages']]
        for n in covered:
            assert n not in records and win['started_ns']<=frames[n]['capture_field_ns']<=frames[n]['publish_ns']<=win['returned_ns']
            records[n]=dict(task=win['task'],call=call,turn=t,projected_source=n in prepared,
                            delivered=frames[n]['main_turns'])
        for stage in win['stages']:
            r=frames[stage['step']]
            assert stage['evidence']==r['evidence'] and stage['capture_ns']==r['capture_field_ns']
        if win['projected']:
            assert prepared[-1]==covered[-1] and t+1 in frames[prepared[-1]]['main_turns']
        summary.append(dict(turn=t,execution=ek,action=o['action'],command=o['cmd'],receipt=o['receipt'],
            seen=covered,prepared=prepared,auto=prepared[-1] if win['projected'] else None,
            first_control_ns=first,dispatch_ns=d['wall_ns'],last_control_ns=last,
            start=o['start'],end=o['end'],ctrl_steps=o['end']-o['start'],scan_count=len(stamps)-1,
            y0=bx(stamps[0])['xyz'][1],y1=bx(stamps[-1])['xyz'][1],z0=bx(stamps[0])['xyz'][2],
            z1=bx(stamps[-1])['xyz'][2],finger_only_n=len(free),opposed_air_mm=max(
                (bx(s)['clearance']*1000 for s in free), default=None),
            support_rows=sum(1 in bx(s)['links'] for s in stamps),end_links=bx(stamps[-1])['links'],
            end_fingers=stamps[-1]['fingers'],end_tcp=stamps[-1]['tcp']))
    assert offset==len(phys) and set(records)==set(frames)
    return records,summary


def audit(tag,version):
    report,(ev,raw,task,ops,clock,reg)=originals(tag,version)
    unknown=report['end']['unknown']
    print('registered',tag,reg['review_mode'],reg['signal'],reg['code'],'unknown',unknown,flush=True)
    assert reg['history_gallery']
    fr=report['frames']
    totals,turns,calls,answers=main_wires(raw,ev,task,fr)
    if not unknown:
        chain(ev,ops,clock,fr,turns,calls,answers,report['physical'])
    photos=inputs(raw,turns)
    owner,controls=trace(ev,ops,raw,clock,turns,calls,fr,unknown)
    assert not ev['auto_opinion']
    signal_location=rows(raw['evaluation/a11.jsonl'])[0]['objects']['21']['xyz']
    snaps=[]
    for sample in ev['sample']:
        from .panda_region import exposure
        f=exposure(raw,sample)
        snaps.append(dict(id=sample['snapshot_id'],step=sample['state']['steps'],
            visible=signal(f,signal_location),wire=[n for n,pictures in photos.items()
                if any(x==sha(f['agentview'].tobytes()) for _,_,x,_ in pictures)]))
    reads=[]
    for cid,call in calls.items():
        if call['tool']!='sensor_history':
            continue
        args=call['args']
        row=dict(cid=cid,**call)
        req=[x for x in ev['sensor_request'] if x['call_id']==cid]
        if req:
            r=one(req)
            result=one(e for e in ev['sensor_result'] if e['call_id']==cid)
            assert turns[call['turn']]['accepted_ns']<=r['wall_ns']<=result['wall_ns']
            assert r['source']=='self'
            resolved=dict(args)
            if 'overview' in args or {'from_step','through_step'}&set(args):
                resolved.setdefault('overview','agentview')
            assert resolved==r['args']
            row.update(receipt=result['result'],normalized=resolved)
        if cid in answers:
            n,echo=answers[cid]
            row.update(echo_turn=n,echo=json.loads(echo))
        if req and 'step' in args and result['result'].get('status')=='read':
            key=args['step']
            ref=fr[key]
            deliveries=[]
            for n,pics in photos.items():
                if turns[n]['preflight_ns']<result['wall_ns']:continue
                delivered=[pixel for text,digest,pixel,_ in pics if 'Sensor capture' in text]
                if all(h in delivered for h in ref['image_sha256']): deliveries.append(n)
            row.update(pair_after=deliveries)
        for g in ev['gallery_prepared']:
            if g['call_id']!=cid: continue
            pic=gallery(g,args,owner,raw,fr,photos,answers,turns,report['run'])
            assert g['consumer']==task['id']
            row.update(gallery=pic)
            if pic['accepted_after']:
                n=pic['accepted_after'][0]
                after=[q['turn'] for q in controls if q['first_control_ns']>=turns[n]['accepted_ns']]
                row['later_dispatched_turns']=after
                row['quarantine_before_read']=any(i['wall_ns']<g['started_ns'] for i in ev['isolated'])
        reads.append(row)
    assert len([e for e in reads if 'gallery' in e])==len(ev['gallery_prepared'])
    ys=[controls[0]['y0'],controls[-1]['y1']]
    report.update(authority='original only; no new inference, action or recovered permission',
        mode=reg['review_mode'],task=reg['task'],cost=totals,main=turns,reads=reads,motion=controls,owners=owner,
        snapshots=snaps, refusals=ev['refused'],isolation=ev['isolated'],failed_ack=ev['unverified_ack'],
        net_y_mm=1000*(ys[1]-ys[0]),occupied_air_peak_mm=max((x['opposed_air_mm'] or 0) for x in controls),
        terminal_answer=ev['answer'][-1]['text'])
    print('gallery',[(r['turn'],r['args'],r.get('echo_turn'),r.get('later_dispatched_turns')) for r in reads],
        'commands',[(a['turn'],a['action']) for a in controls],'Y',report['net_y_mm'],'air',report['occupied_air_peak_mm'],totals,flush=True)
    save(tag+'.json',report)


if __name__=='__main__':
    for pair in sys.argv[1:]:audit(*pair.split(':'))
