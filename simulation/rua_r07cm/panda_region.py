"""Cross-check Panda C directly from original subsets, not the published score.

Monitor A physical checker now also used by Scientist. For independence add
step-level closure and site checks and rederive the region with a second
implementation from the archived sensor packet and the actual main echo.
"""
from collections import Counter
from io import BytesIO
import json
import sys

import cv2
import numpy as np
from scipy import ndimage

from rua_r07m.panda import (actual_physics, frames, chain, auxiliary, cost, one,
                             main_wires, sha, opposed)
from rua_r07bm.cross import (ROOT, OUT, ledger, rows, surface, corners, exposure, save)


def subset(tag, version):
    return ledger(tag, ROOT/('R07C-'+version)/tag)


def ranges(f, q):
    c, x, y = q['camera'], q['x'], q['y']
    rgb, z, k, t = (f[c+s] for s in ('','_z','_K','_T'))
    hand = json.loads(str(f['hand']))
    assert float(f['time']) == hand['time']
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(int)
    h, sat, value = hsv[y, x]
    assert sat >= 48 and value >= 20
    near = abs((hsv[..., 0] - h + 90) % 180 - 90) <= 7
    eligible = near & (hsv[..., 1] >= max(48, .60*sat)) & (hsv[..., 2] >= 20)
    kernel = np.ones((3, 3), bool)
    all_labels, _ = ndimage.label(eligible, structure=kernel)
    key = all_labels[y, x]
    mask = all_labels == key
    assert key and mask.sum() >= 16
    inner = ndimage.binary_erosion(mask, structure=kernel, border_value=0)
    v, u = np.nonzero(mask)
    valid = mask & np.isfinite(z) & (z > 0)
    j, i = np.nonzero(valid)
    xyz = (np.stack([i, j, np.ones(len(i))], axis=1) @ np.linalg.inv(k).T) * z[j,i,None]
    world = xyz @ t[:3,:3].T + t[:3,3]
    along = (world - hand['site_world_m']) @ hand['jaw_axis_world']
    assert np.isclose(np.linalg.norm(hand['jaw_axis_world']),1)
    core = world[inner[valid]]
    both = np.array([world.min(0),world.max(0)])
    return dict(pixel_bounds_xyxy=[int(u.min()),int(v.min()),int(u.max()),int(v.max())],
        pixels=len(u), depth_samples=len(i), seed_on_rim=not bool(inner[y,x]),inner_pixels=len(core),
        inner_world_min_max_m=[core.min(0).tolist(),core.max(0).tolist()] if len(core) else None,
        clipped_by_frame=bool(v.min()==0 or u.min()==0 or v.max()==z.shape[0]-1 or u.max()==z.shape[1]-1),
        world_xyz_min_m=both[0].tolist(),world_xyz_max_m=both[1].tolist(),
        along_jaw_from_TCP_m=[float(along.min()),float(along.max())],
        inner_high_minus_lowest_pad_m=float(core[:,2].max()-corners(hand)[0]) if len(core) else None)


def check_region(raw, ev, turns, calls, echoes, proposed):
    samples = rows(raw['evaluation/a11.jsonl'])
    checks = surface('',raw,ev,turns,calls,echoes,samples,True)
    sources = {e['snapshot_id']:e for e in ev['sample']}
    for r in checks:
        payload = json.loads(echoes[r['call']][1])
        data = payload.get('visible_region')
        assert proposed == (data is not None)
        q = r['query']
        f = exposure(raw,sources[q['snapshot_id']])
        if proposed:
            if 'unknown' in data:
                r['region'] = data
                continue
            calc = ranges(f,q)
            for k,v in calc.items():
                if v is None or type(v) in (int, bool) or k.startswith('pixel'):
                    assert v == data[k], (k,v,data[k])
                else:
                    assert np.allclose(v,data[k],rtol=0,atol=.00000501), (k,v,data[k])
            r['region'] = data
            top = r['point'][2]+r['target']['top_minus_point_mm']/1000
            r['relative_to_box_top_mm'] = dict(
                full=(calc['world_xyz_max_m'][2]-top)*1000,
                inner=(calc['inner_world_min_max_m'][1][2]-top)*1000 if calc['inner_pixels'] else None)
    return checks



def physical(raw, ops, clock):
    p, center = actual_physics(raw, ops, clock)
    observations = rows(raw['evaluation/a11.jsonl'])
    segments = {}
    matches = []
    for sample in observations:
        target = sample['objects']['19']
        # Independently check the cuboid exterior against its quaternion instead of
        # interpreting the numerical support flag as proof that a lift occurred.
        from scipy.spatial.transform import Rotation
        orientation = Rotation.from_quat(np.roll(target['quat'],-1)).as_matrix()
        zmin = target['xyz'][2] - abs(orientation[2]) @ [.039,.0245,.026]
        assert abs(zmin-target['clearance']) < 1e-8
        pairs = [x[2:4] for x in sample['pairs'] if 19 in x[2:4]]
        others = {b for pair in pairs for b in pair if b!=19}
        finger_pair = bool(others & {14,15}) and bool(others & {16,17})
        if finger_pair and not others-{14,15,16,17} and zmin>0:
            matches.append(zmin)
        if sample['action']=='close':
            key = sample['key'][0]
            if key not in segments:
                segments[key] = dict(start=sample['time'],pairs=0,opposed=0,
                                     earliest_pad_center_above_box_mm=1000*(min(p[2] for p in sample['pads'])-
                                                         (2*target['xyz'][2]-zmin)))
            record = segments[key]
            record['pairs'] += int(finger_pair)
            record['opposed'] += int(opposed(sample))
            record['end'] = sample['time']
    p['closures'] = segments
    p['geometric_paired_peak_mm'] = 1000*max(matches) if matches else None
    return p, center


def quarantined(raw, ops, clock):
    """Check scans of a contact stop. Never coerce it into an accepted dispatch."""
    samples = rows(raw['evaluation/a11.jsonl'])
    cursor = end = 0
    anomalies = []
    operations = {}
    for op in ops:
        first = cursor
        rec=op['receipt']
        assert op['start']==end and not op['late']
        assert op['end']==op['start']+rec['steps']
        assert op['width']==25 and op['scans']==rec['steps']*25
        assert len(op['samples'])==op['scans']+1
        for i, observed in enumerate(op['samples']):
            sample = samples[cursor]
            cursor+=1
            terminal=i==op['scans']
            assert sample['key']==[rec['execution'],op['revision']]
            assert terminal == sample['terminal']
            idx=[rec['steps'],26] if terminal else [i//25+1,i%25+1]
            assert observed[:2]==sample['index']==idx
            assert observed[2]==sample['time'] and observed[3]==sample['fingers']
            assert abs(sample['time']-(op['start']*.05 + .002*i))<1.e-8
        operations[rec['execution']]=dict(receipt=rec, action=op['action'],start=op['start'],
            end=op['end'],errors=op['errors'], scans=op['scans'], error=op['error'])
        if op['errors']:
            assert rec['status']=='unknown' and rec['first']['sample']==op['errors'][0][0]
            assert op is ops[-1] and not rec['stop_confirmed']
            for sample in samples[first:cursor]:
                if sample['terminal'] or sample['error'] or any(sample['index']==issue[0] for issue in op['errors']):
                    anomalies.append(dict(index=sample['index'],terminal=sample['terminal'],tcp=sample['tcp'],
                        fingers=sample['fingers'], error=sample['error'],pairs=[
                            x for x in sample['pairs'] if set(x[2:4]) & {14,15,16,17}]))
        end = op['end']
    assert len(samples)==cursor and len(operations)==len(ops)
    inputs = [v for v in clock if v['kind']=='input']
    assert [v['step'] for v in inputs]==list(range(ops[0]['end']+1,end+1))
    ref=samples[ops[0]['scans']]
    return dict(steps=end,operations=operations,anomalies=anomalies,integrator_scans=cursor-len(ops),
                segment_checks=len(ops),inputs=len(inputs),last=sample,
                start=ref['objects']['19'],unknown=True),ref['objects']['21']['xyz']


def originals(tag, version):
    run,raw,manifest,reg,ev,ledger_rows = subset(tag,version)
    assert reg['source']=='autonomous'
    if tag=='R07S202':
        # Capture this exception in the result. Listed postprocessors are
        # absent from the pinned runtime imports. Their bytes at run time
        # are not reconstructed from the later commit.
        assert reg['worktree_status'].splitlines()==[
            '?? simulation/rua_r07c/'+k for k in ('cross_b.py','cross_b.txt','physical.py')]
    else:
        assert not reg['worktree_status']
    assert reg['scene']=='R07W' and reg['pad_relations'] and reg['sensor_stream']
    task = one(ev['current_user_task'])
    assert task['task']==reg['task'] and sha(task['task'].encode())==reg['task_sha256']
    ops,clock=rows(raw['control/audit.jsonl']),rows(raw['clock.jsonl'])
    p, center=(quarantined if ledger_rows[-1]['unknown'] else physical)(raw,ops,clock)
    refs = frames(raw,clock,center)
    print(tag, reg['code'], run, p['steps'], p.get('net_y_mm'), p.get('max_clearance_mm'),p.get('tail_s'),p.get('withdraw_mm'),
          'grips',list(p.get('closures',{}).values()),flush=True)
    return dict(version=version,run=run,worktree_status=reg['worktree_status'],tag=tag,code=reg['code'],manifest=manifest,
                task_hash=reg['task_sha256'], signal=reg['signal'], region=reg['visible_region'],
                start_rgbd=sha(raw['1.npz']),xml=sha(raw['actual.xml']),end=ledger_rows[-1],
                physical=p,frames=refs, renderer=[c for c in clock if c['kind'].startswith('renderer')],
                wall_s=(ledger_rows[-1]['wall_ns']-min(r['wall_ns'] for r in ledger_rows if r.get('wall_ns')))/1e9
                ), (ev,raw,task,ops,clock,reg)


def complete(tag, version):
    r,(ev,raw,task,ops,clock,reg) = originals(tag,version)
    p,refs=r['physical'],r['frames']
    counts,turns,calls,echoes=main_wires(raw,ev,task,refs)
    windows=chain(ev,ops,clock,refs,turns,calls,echoes,p)
    side=auxiliary(raw,ev,task,refs,calls,turns,windows)
    r.update(cost=counts, requests=turns, calls=calls, auxiliary=side,
             surfaces=check_region(raw, ev, turns, calls, echoes, r['region']),
             answer=ev['answer'][-1].get('text'))
    feedback=[]
    written = {x.get('call_id') for x in p['operations'].values()}
    for e in ev['receipt']:
        result=e['result']
        cid=e.get('call_id')
        if result.get('status')=='not_started' and cid in calls:
            assert cid not in written
            feedback.append(dict(call=cid, **calls[cid],reason=result.get('reason') or
                                 (result.get('output') or {}).get('error'),observed=cid in echoes))
    r.update(rejections=feedback, first_exposures=[(i,v['main_turns'][:1]) for i,v in refs.items()])
    print('cost',counts,'surface',len(r['surfaces']), 'rejected', [(x['turn'],x['tool']) for x in feedback], flush=True)
    return r,(ev,raw,turns,calls,echoes)


def pair():
    a,b = [complete(tag,ref)[0] for tag,ref in (('R07S201','f49c5f59'),('R07S202','2e5d7dd1'))]
    for k in ('code','task_hash','start_rgbd','xml','signal'):
        assert a[k]==b[k],k
    assert a['region'] and not b['region']
    assert a['code'].startswith('c31dcdd1')
    for r in (a,b):
        save(r['tag']+'.json',r)



def stopped():
    r,(ev,raw,task,ops,clock,reg) = originals('R07S203','2e5d7dd1')
    assert r['end']['unknown'] and r['end']['locked'] and not r['renderer']
    assert not ev['answer'] and len(ev['preflight'])==5
    totals=Counter()
    for i,(pre,got,charge) in enumerate(zip(ev['preflight'],ev['delivery'],ev['charge'],strict=True),1):
        w=raw[str(i)+'.wire']
        rep=json.loads(raw[str(i)+'.response'])
        assert pre['wire']==got['wire']==sha(w) and got['accepted_response']
        totals.update(cost(json.loads(w),rep,pre['expected'],'low'))
        assert totals['tokens']==charge['spent']
    gallery=one(ev['gallery_prepared'])
    request=one(ev['sensor_request'])
    call=one(one(rep['choices'])['message']['tool_calls'])
    assert call['id']==gallery['call_id']==request['call_id']
    assert json.loads(call['function']['arguments'])==request['args']=={'overview':'agentview'}
    assert call['function']['name']=='sensor_history' and request['source']=='self'
    assert not any(k.endswith('.wire') and int(k[:-5])>5 for k in raw)
    assert got['wall_ns']<=request['wall_ns']<=gallery['ready_ns']<=r['end']['wall_ns']
    assert not any(x['kind']=='input' and x['ns']>=request['wall_ns'] for x in clock)
    samples=rows(raw['evaluation/a11.jsonl'])
    first=ops[-1]['receipt']['first']
    contact=one(row for row in samples if row['key'][0]==ops[-1]['receipt']['execution']
                and row['index']==first['sample'])
    assert first['sample']==[29,5] and first['reason']=='unexpected contact'
    assert ops[-1]['error']=='contact_latch'
    r.update(prepared=gallery,contact=contact,cost=totals,delivery=None)
    print('unknown',r['tag'],totals,first,contact['fingers'],gallery['grid'],flush=True)
    save(r['tag']+'.json',r)


if __name__=='__main__':
    for arg in sys.argv[1:]:
        {'pair':pair,'stopped':stopped}[arg]()
