"""R07-B independent archive accounting. No simulator, actor, model or scorer.

Read Scientist's frozen original subsets, including adverse and untriggered
cases. Never import the implementation or its analysis outputs. Reuse A
Monitor's byte/receipt/25-substep checks and add independent controls.
"""
from base64 import b64decode
from collections import defaultdict
from io import BytesIO
from itertools import product
import json
import math
import os
from pathlib import Path
import re

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from rua_r07m.panda import (read_subset, one, sha, actual_physics, frames, main_wires, chain,
                             auxiliary, cost, opposed)
from .addresses import project

S = '9732d2b5b46e339b54ea603d5c7185766dfb1ce4'
D = '2f8d829add0fa834a833c9f760dbf48804cbaba3'
RAW = 'ea44ca5c16ecee16e710927f4f65ccba41b0d5b0'
ROOT = Path(os.environ['OPENARM_SIM_ROOT'])/'R05M-sources'
OUT = Path(os.environ['R04_OUTPUT'])
B = ROOT/'R07B-ea44ca5c/results'


def rows(raw):
    return list(map(json.loads,raw.splitlines()))


def save(file,obj):
    (OUT/file).write_text(json.dumps(obj,indent=2,allow_nan=False))


def ledger(tag, root):
    run, allraw, manifest = read_subset(root)
    raw = {k.split('/',1)[1]:v for k,v in allraw.items() if k.startswith(run+'/')}
    registration = json.loads(allraw['g-attempt-'+tag])
    stem = one(k for k in raw if re.fullmatch('[0-9a-f]{32}\\.jsonl',k))
    events = rows(raw[stem])
    grouped = defaultdict(list)
    for i,e in enumerate(events,1):
        assert e['id']==stem.split('.')[0]+'/'+str(i)
        grouped[e['kind']].append(e)
    assert events[-1]['kind']=='end'
    return run, raw, manifest, registration, grouped, events


def exposure(raw, sample):
    k = str(sample['source_index'])+'.npz'
    with np.load(BytesIO(raw[k]), allow_pickle=False) as z:
        for field,h in sample['hashes'].items():
            assert sha(z[field].tobytes())==h
        state = sample['state']
        assert float(z['time'])==state['time'] and int(z['steps'])==state['steps']
        return {k:z[k] for k in ('hand','eef','time',*sample['hashes'])}


def visible_snapshots(wire):
    for m in wire['messages']:
        body=m.get('content')
        if not isinstance(body,list) or not body or not body[0].get('text','').startswith('{"snapshot":'):
            continue
        identity = json.loads(body[0]['text'])['snapshot']['snapshot_id']
        pics = []
        for part in body:
            if part['type']=='image_url':
                uri = part['image_url']['url']
                assert uri.startswith('data:image/png;base64,')
                a=np.asarray(Image.open(BytesIO(b64decode(uri.split(',')[1], validate=True))))
                pics.append(sha(a.tobytes()))
        if pics:
            yield identity,pics


def corners(hand):
    # Explicit 8-corner enumeration, independent of abs(rot) support functions.
    signs = np.asarray(list(product([-1,1],repeat=3)))
    bounds = []
    for box in hand['boxes']:
        if not box['link'].endswith('_tip'):
            continue
        local = np.asarray(box['center_site_m'])+signs*np.asarray(box['half_site_m'])
        world = np.asarray(hand['site_world_m']) + local @ np.asarray(hand['site_to_world']).T
        bounds.append([float(world[:,2].min()),float(world[:,2].max())])
    assert len(bounds)==2
    return [min(bb[0] for bb in bounds),max(bb[1] for bb in bounds)]


def object_frame(e,point):
    # A terminal sample is a numerical reference, not a vision label or ground
    # truth for a real robot. Report distances to all faces, not a class gate.
    o = e['objects']['19']
    R = Rotation.from_quat(np.roll(o['quat'],-1))
    local=R.inv().apply(point-np.asarray(o['xyz']))
    half=np.array([.039,.0245,.026])
    sides=np.abs(local)-half
    return dict(local_m=local.tolist(),signed_face_residuals_mm=(sides*1000).tolist(),
                nearest_axis='xyz'[int(np.argmin(abs(sides)))], support_links=o['links'],
                clearance_mm=1000*o['clearance'], object_world_m=o['xyz'],
                top_minus_point_mm=1000*float(o['xyz'][2]+np.abs(R.as_matrix()[2])@half-point[2]))


def surface(tag, raw, ev, turns, calls, echoes, samples, proposed):
    states={e['snapshot_id']:e for e in ev['sample']}
    delivered=defaultdict(list)
    for t in turns:
        w=json.loads(raw[f'{t}.wire'])
        for sid,pics in visible_snapshots(w):
            assert sid in states
            hashes=states[sid]['hashes']
            assert pics==[hashes[k] for k in ('agentview','robot0_eye_in_hand')]
            delivered[sid].append(t)
    terminal={round(row['time']*20):row for row in samples if row['terminal']}
    out=[]
    for event in ev['receipt']:
        r=event['result']
        cid=event.get('call_id')
        if not isinstance(r,dict) or 'world_m' not in r or 'query' not in r:
            continue
        q=r['query']
        call=calls[cid]
        assert call['tool']=='surface_point' and call['args']==q
        sid=q['snapshot_id']
        state=states[sid]
        t=state['state']['steps']
        f=exposure(raw,state)
        cam=q['camera']
        z=f[cam+'_z']
        T=f[cam+'_T']
        K=f[cam+'_K']
        x,y=q['x'],q['y']
        xyz=np.linalg.solve(K,[x,y,1.])*z[y,x]
        point=(T@np.r_[xyz,1.])[:3]
        assert r['axial_m']==z[y,x] and np.allclose(point,r['world_m'],atol=1e-10,rtol=0)
        h=json.loads(str(f['hand']))
        assert h['time']==float(f['time'])==r['measured_sim_s']
        assert state['state']['id']==r['state_id']
        limits=corners(h)
        relation=r.get('pad_relation')
        assert proposed==(relation is not None)
        echo_turn,serialized=echoes[cid]
        message=json.loads(serialized)
        if relation:
            assert np.allclose(limits,relation['pad_world_z_m'],atol=1e-12,rtol=0)
            assert abs(relation['surface_z_minus_lowest_pad_m']-(point[2]-limits[0]))<1e-10
        assert message.get('pad_relation')==relation and message['world_m']==r['world_m']
        frozen=terminal[t]
        assert abs(frozen['time']-h['time'])<1e-8
        out.append(dict(call=cid,request=call['turn'], delivered=echo_turn, step=t,
            image_exposed_by_call=any(n<=call['turn'] for n in delivered[sid]),query=q,
            point=point.tolist(),bounds=limits, pad_echo=bool(relation),
            site_minus_eef_mm=(1000*(np.asarray(h['site_world_m'])-f['eef'])).tolist(),
            quality=r['quality'], span_mm=r['depth_span_m']*1000, target=object_frame(frozen,point)))
    return out


def original(tag):
    root=B/tag
    run,raw,manifest,reg,ev,ledger_rows=ledger(tag,root)
    assert reg['code']==S and not reg['worktree_status'] and reg['source']=='autonomous'
    proposed=tag in ('R07S102','R07S103')
    assert reg['pad_relations'] is proposed and reg['scene']==('R05W' if tag in ('R07S101','R07S102') else 'R07W')
    assert reg['signal']=='aircue' and reg['review_mode']=='latest-live' and reg['world_delta']
    assert any(m['id']=='qwen4' and m['meta']['n_ctx']==32768 and m['status']['value']=='loaded' for m in reg['model'])
    task=one(ev['current_user_task'])
    goal=Path('rua_r06/air_task.txt').read_text().strip()
    assert reg['task']==task['task']==goal and reg['task_sha256']==sha(goal.encode())
    ops,clock=rows(raw['control/audit.jsonl']),rows(raw['clock.jsonl'])
    phys,center=actual_physics(raw,ops,clock)
    refs=frames(raw,clock,center)
    print(tag,run,phys['steps'],'main',len(ev['preflight']),flush=True)
    counts,turns,calls,echoes=main_wires(raw,ev,task,refs)
    windows=chain(ev,ops,clock,refs,turns,calls,echoes,phys)
    side=auxiliary(raw,ev,task,refs,calls,turns,windows)
    assert side is None
    all_samples=rows(raw['evaluation/a11.jsonl'])
    surfaces=surface(tag,raw,ev,turns,calls,echoes,all_samples,proposed)
    command_maps={}
    actual_tools=[]
    public={}
    for i in turns:
        wire=json.loads(raw[str(i)+'.wire'])
        specs={t['function']['name']:t['function'] for t in wire['tools']}
        if i==1:
            actual_tools=list(specs)
        command_maps[i]={}
        for n in ('move','preview_move'):
            props=specs[n]['parameters']['properties']
            assert set(props['frame']['enum'])>={'world','world_delta'}
            command_maps[i][n]=dict(modes=props['frame']['enum'],xyz=props['xyz_m'])
        msg=one(json.loads(raw[str(i)+'.response'])['choices'])['message']
        public[i]=dict(text=msg.get('content'),calls=[
            dict(tool=c['function']['name'],cid=c['id'],args=json.loads(c['function']['arguments']))
            for c in msg.get('tool_calls') or []])
    assert all(m==command_maps[1] for m in command_maps.values())
    rejects=[]
    for r in ev['receipt']:
        res=r['result']
        if res.get('status')=='not_started':
            cid=r['call_id']
            rejects.append(dict(call=cid,turn=calls[cid]['turn'],tool=calls[cid]['tool'],
                reason=res.get('reason') or (res.get('output') or {}).get('error'),
                logged=cid in echoes,physical_dispatch=any(
                    v.get('call_id')==cid for v in phys['operations'].values())))
    change=one(r for r in clock if r['kind']=='renderer_change_after_sample')
    changed=change['step']
    win=one(w for w in windows.values() if w['start']<changed<=w['end'])
    this=phys['operations'][win['execution']]
    after=phys['operations'][list(windows)[list(windows).index(win['execution'])+1]]
    seen=win['stages'][-1]['step']
    first=next(k for k in sorted(refs) if k>changed)
    old=max(k for k in refs if k<=changed)
    assert refs[old]['check']['median_rgb'][2]>refs[old]['check']['median_rgb'][0]
    assert refs[first]['check']['median_rgb'][0]>refs[first]['check']['median_rgb'][2]
    assert seen>=first and refs[seen]['check']['median_rgb'][0]>refs[seen]['check']['median_rgb'][2]
    t=this['echo_turn']
    assert t in refs[seen]['main_turns'] and t<=after['turn']
    delay=(after['first_input_ns']-refs[first]['capture_field_ns'])/1e9
    row=next(x for x in clock if x['kind']=='input' and x['step']==after['first_control'])
    link=dict(signal_change_step=changed,last_old=old,first_published=first, delivered=seen,
        next_request=t,successor=after['turn'], effect=after['object_end'],
        physical_gap_s=row['sim']-win['end']*.05,
        first_new_packet_to_successor_wall_s=delay,
        return_to_successor_s=(after['first_input_ns']-win['returned_ns'])/1e9,
        new_packet_sha=refs[first]['evidence'],delivered_packet_sha=refs[seen]['evidence'])
    if tag=='R07S103':
        refused=one(x for x in rejects if x.get('reason')=='release_support_unconfirmed')
        assert not refused['physical_dispatch']
    vram=[int(line.split(',')[1].split()[0]) for line in (root/'gpu.csv').read_text().splitlines() if 'MiB' in line]
    return dict(tag=tag,src=S,archive=manifest,run=run, task=sha(goal.encode()),
        scene=reg['scene'],proposed=proposed,tools=actual_tools,commands=command_maps[1],
        upfront=dict(xml=sha(raw['actual.xml']),initial_frame=sha(raw['1.npz'])),
        physical=phys,cost=counts,side=side,wall_s=(ledger_rows[-1]['wall_ns']-
            min(r['wall_ns'] for r in ledger_rows if r.get('wall_ns')))/1e9, gpu_sample_mib=max(vram),
        gpu_samples=len(vram),model=reg['model'],end=ledger_rows[-1], surfaces=surfaces,
        frames=refs, delivered=[k for k,r in refs.items() if r['main_turns']],
        unaccepted=rejects, handoff=link,public=public,requests=turns,
        photos_held=len(refs),commanded_tools=len(calls),
        archive_saves=[x['result'] for x in ev['asset_result']])

def historical():
    run,c,_,_,events,order=ledger('R07S003',ROOT/'R07S003')
    ref=(B/'C.trace.jsonl').read_bytes()
    target=run+'/evaluation/trace.jsonl'
    old_manifest={s.split()[1]:s.split()[0] for s in (ROOT/'R07S003/originals.sha256').read_text().splitlines()}
    assert sha(ref)==old_manifest[target]
    trace=ref.splitlines()
    views=one(x['views'] for x in events['references'] if x['wall_ns']<events['preflight'][13]['wall_ns']
              and x['wall_ns']>events['charge'][12]['wall_ns'])
    frames=sorted(int(k[10:-4]) for k in c if k.startswith('r05-frame-'))
    io=rows(c['io.jsonl'])
    final_command=one(r for r in io if r['index']==7 and 'command' in r)
    clocks=rows(c['clock.jsonl'])
    return dict(command=final_command['command'],motion_catalog=frames,views=views,
        captures=[dict(source_index=r['source_index'],step=r['state']['steps']) for r in events['sample']],
        final_clock=clocks[-1],last_sample=max(r['step'] for r in clocks if r['kind']=='sample'),
        physical_last=len(trace), terminal_archive=(run+'/7.npz') in old_manifest,
        terminal_bytes_in_subset='7.npz' in c, c_trace_hash=sha(ref),end=order[-1]),c,trace


def query(tag, c, ctx):
    folder=B/tag
    for s in (folder/'SHA256SUMS').read_text().splitlines():
        h,n=s.split()
        assert sha((folder/n).read_bytes())==h
    req=(folder/'input.wire').read_bytes()
    meta=json.loads((folder/'pre.json').read_bytes())
    raw=(folder/'output.response').read_bytes()
    response=json.loads(raw)
    summary=json.loads((folder/'summary.json').read_bytes())
    assert meta['sha256']==sha(req) and meta['code']==D
    w=json.loads(req)
    base=json.loads(c['14.wire'])
    if tag=='R07H101':
        assert req==c['14.wire']
    else:
        candidate=project(base,ctx['views'])
        assert candidate!=base and w==dict(candidate,max_tokens=32768-8-meta['count'])
    charged=cost(w,response,meta['count'],'low')
    assert summary['usage']==response['usage'] and summary['sent_to_executor'] is False
    output=one(response['choices'])['message']
    assert summary['calls']==output['tool_calls']
    fn=one(output['tool_calls'])['function']
    args=json.loads(fn['arguments'])
    schema=one(x['function'] for x in w['tools'] if x['function']['name']==fn['name'])
    if fn['name']=='sensor_history':
        available=args.get('step') in ctx['motion_catalog']
    elif fn['name']=='past_view':
        available=args.get('index') in ctx['views']
    else:
        raise ValueError('other strategy')
    summary=dict(sha=sha(req),response=sha(raw),charged=charged,tool=schema['name'],arguments=args,
                 offered=True,available=available,wall_s=summary['wall'],dispatch_recorded=False)
    print(tag,fn['name'],args,available,flush=True)
    return summary


def fork(tag,c,trace):
    run,raw,manifest,reg,ev,es=ledger(tag,B/tag)
    assert reg['code']==D and not ev['preflight']
    ops=rows(raw['control/audit.jsonl'])
    original=rows(c['control/audit.jsonl'])
    assert all(not k.endswith(('.wire','.response')) for k in raw)
    command=one(r for r in ev['r07b_control'])
    assert command['source']==reg['source'] and run!=command['source']
    same=60 if tag=='R07D101' else 34
    assert raw['evaluation/trace.jsonl'].splitlines()[:same]==trace[:same]
    assert all(r['cmd']==original[j]['cmd'] for j,r in enumerate(ops) if r['end']<=same)
    assert [r['cmd'] for r in ops[:2]]==[r['cmd'] for r in original[:2]]
    if same==34:
        assert ops[2]['cmd']==dict(original[2]['cmd'],xyz=[*original[2]['cmd']['xyz'][:2],.032])
    assert original[-1]['cmd']['xyz']==[0.,0.,.04] and ops[3]['cmd']==original[3]['cmd']
    effects=ev['r07b_effect']
    assert len(effects)==len(ev['dispatch'])==len(ev['authorized'])==len(ops)-1==4
    for j,dis in enumerate(ev['dispatch']):
        assert dis['cmd']==ops[j+1]['cmd'] and effects[j]['result']['execution']==dis['execution']
        assert dis['execution']==ops[j+1]['receipt']['execution']
    assert effects[-1]['command']['frame']=='world_delta'
    assert effects[-1]['command']['xyz_m']==[0.,0.,.04]
    before=np.array(ev['authorized'][-1]['before']['eef'])
    assert np.allclose(ops[-1]['cmd']['xyz'],before+[0,0,.04],atol=1e-12,rtol=0)
    physical,_=actual_physics(raw,ops,rows(raw['clock.jsonl']))
    end=rows(raw['evaluation/a11.jsonl'])[-1]
    print(tag,same,'steps, changed request resolved',ops[-1]['cmd']['xyz'],
          'clearance',end['objects']['19']['clearance'],flush=True)
    return dict(tag=tag,src=D,subset=manifest,run=run,prefix=same, physical=physical,
        control=command, commands=[o['cmd'] for o in ops],last_origin=before.tolist(),
        terminal=dict(opposed=opposed(end),object=end['objects']['19'],tcp=end['tcp']),end=es[-1])


def main():
    for s in ('R07S101','R07S102','R07S103','R07S104'):
        record=original(s)
        print(s,record['cost'],record['handoff']['delivered'],flush=True)
        save(s+'.json',record)
    info,raw,trace=historical()
    save('C.json',info)
    for q in ['R07H101','R07H102']:
        save(q+'.json',query(q,raw,info))
    for d in ['R07D101','R07D102']:
        save(d+'.json',fork(d,raw,trace))


if __name__=='__main__':
    main()
