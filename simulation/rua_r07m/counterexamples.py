"""Post-exit R07-A controls. Never import in an actor or expose evaluator fields."""
from collections import defaultdict
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from .panda import match, mm, one, read_subset, sha
from .handoff import Handoff, Capture


def geometry(raw, ms):
    # r01_a11_guard.scan records d.geom_xpos for PAD(69,72).
    world = ET.fromstring(raw['actual.xml']).find('worldbody')
    bodies = list(world.iter('body'))
    geometry_ids = [g for node in [world,*bodies] for g in node.findall('geom')]
    pads = [geometry_ids[k] for k in (69,72)]
    assert [p.get('name') for p in pads]==['gripper0_finger1_pad_collision','gripper0_finger2_pad_collision']
    assert all(p.get('type')=='box' for p in pads)
    radii = [math.hypot(*map(float,p.get('size').split())) for p in pads]
    half = np.array(list(map(float,bodies[18].find('geom').get('size').split())))
    assert half.tolist()==[.039,.0245,.026]
    for g in bodies[18].findall('geom'):
        assert g.get('type')=='box' and np.array_equal(half,list(map(float,g.get('size').split())))
        assert list(map(float,g.get('pos','0 0 0').split()))==[0.,0.,0.]
        assert list(map(float,g.get('quat','1 0 0 0').split()))==[1.,0.,0.,0.]
    rows = defaultdict(list)
    for line in raw['evaluation/a11.jsonl'].splitlines():
        e = json.loads(line)
        rows[e['key'][0]].append(e)
    summary = []
    for op, states in rows.items():
        segment = ms[op]
        if segment['action']!='close':
            continue
        bounds,tops = [],[]
        for x in states:
            box = x['objects']['19']
            matrix = Rotation.from_quat(np.roll(box['quat'],-1)).as_matrix()
            top = box['xyz'][2] + abs(matrix[2]) @ half
            tops.append(mm(top))
            # Orientation-free enclosing spheres. A positive separation
            # excludes pad contact. Overlap alone does not establish it.
            bounds.append(min(mm(p[2]-radius-top) for p,radius in zip(x['pads'],radii,strict=True)))
        summary.append(dict(execution=op,turn=segment['turn'],samples=len(states),
            object_top_z_mm_range=[min(tops),max(tops)],pad_radius_mm=list(map(mm,radii)),
            min_pad_above_top_bound_mm=min(bounds),terminal_pad_centers_m=states[-1]['pads'],
            min_tcp_z_mm=min(mm(s['tcp'][2]) for s in states),any_finger_rows=segment['finger_rows'],
            opposed_rows=segment['opposed_samples'],first_finger_index=segment['first_finger']))
    return summary


def inspect_bundle(root,prior):
    tag = root.name
    run,archive,manifest = read_subset(root)
    d = {k.split('/',1)[1]:v for k,v in archive.items() if k.startswith(run+'/')}
    result = json.loads((prior/(tag+'.json')).read_bytes())
    assert manifest==result['subset'] and result['run']==run
    ledger = list(map(json.loads,d[result['session']+'.jsonl'].splitlines()))
    ops = result['physical']['operations']
    turns = result['turns']
    refs = {int(k):v for k,v in result['motion_frames'].items()}
    raw = lambda t: d[f'{t}.wire']
    wire = lambda t:json.loads(raw(t))
    runs = lambda t:json.loads(d[f'{t}.response'])['choices'][0]['message']
    controls = []
    plan = []
    seen = Handoff(run,'Panda','motion')
    source = {}
    for n,r in refs.items():
        bound = Capture(*seen.origin,n,str(n),r['evidence'],result['task'],str(n))
        source[n]=bound
        seen.add(bound)
    for key in turns:
        i = int(key)
        w = wire(i)
        assert sha(raw(i))==turns[key]['wire']
        verified = [match(m,refs) for m in w['messages']]
        packets = [source[j] for j in verified if j is not None]
        if packets:
            seen.acknowledge('actual_main',sha(raw(i)),packets)
        calls = runs(i).get('tool_calls') or []
        if len(calls)>1:
            ids = [c['id'] for c in calls]
            entries = [m for m in wire(i+1)['messages'] if m.get('tool_call_id') in ids]
            assert sorted(ids)==sorted(m['tool_call_id'] for m in entries)
            status = [json.loads(m['content']) for m in entries]
            names = [c['function']['name'] for c in calls]
            if 'save_asset' in names:
                assert all(r['status']=='not_started' and
                           r['output']['error']=='unsafe concurrent actions' for r in status)
                assert not any(e.get('call_id') in ids and e['kind']=='asset_result' for e in ledger)
                assert not any(e.get('call_id') in ids for e in ops.values())
            controls.append(dict(turn=i,names=names,states=[r['status'] for r in status],
                tokens=turns[key]['charged'],wall_preflight_through_accept_s=(
                    turns[key]['accepted_ns']-turns[key]['preflight_ns'])/1e9))
        if i<=2:
            for c in calls:
                if c['function']['name']=='surface_point':
                    m = one(m for m in wire(i+1)['messages'] if m.get('tool_call_id')==c['id'])
                    p = json.loads(m['content'])
                    plan.append(dict(turn=i,query=p['query'],world_m=p.get('world_m'),
                                     edge_or_missing=p.get('edge_or_missing'),quality=p.get('quality')))
    assert [i for i,c in source.items() if c not in seen.missing('actual_main')]==result['delivered_to_main']
    report = dict(run=run,closures=geometry(d,ops),first_surface_responses=plan,batches=controls)
    change = result['signal_events']
    if change:
        boundary = one(change)
        k = boundary['step']
        # Cross-check optical phase independently of post-render timestamps.
        assert all((f['check']['median_rgb'][0] > f['check']['median_rgb'][2]) == (n>k)
                   and f['check']['within_sphere_n']==49 for n,f in refs.items())
        n = min(n for n in refs if n>k)
        f = refs[n]
        current = ops[result['handoff']['execution']]
        subsequent = ops[result['handoff']['successor']]
        projected = result['handoff']['projected']
        t = turns[str(result['handoff']['response_after_return'])]
        assert t['images']==2 and t['motion_images']==[projected]
        response = result['handoff']['intermediate'][0]
        assert response['tools']==['observe']
        assert 'red' in response['text'].lower()
        report['effect'] = dict(change_after=k, first_published_red=n, projected=projected,
            prepared_to_return_ms=(current['returned_ns']-f['prepared_ns'])/1e6,
            projected_ready_to_return_ms=(current['returned_ns']-refs[projected]['prepared_ns'])/1e6,
            main_preflight_since_return_s=(t['preflight_ns']-current['returned_ns'])/1e9,
            first_motion_response_tools=response['tools'], images_that_turn=t['images'],
            previous_direction_mm=mm(current['object_end'][1]-current['object_start'][1]),
            next_direction_mm=mm(subsequent['object_end'][1]-subsequent['object_start'][1]),
            response_turn=response['turn'],response_public_text=response['text'],
            controller_inputs_between=0 if current['end']==subsequent['start'] else None,
            first_control_sim_delay=result['handoff']['gap_sim_s'],
            wall_return_to_first_control_s=result['handoff']['return_to_next_control_s'])
    if result['side']:
        side=result['side']
        b = d['r07-opinion/1.wire']
        offered = json.loads(b)['messages'][-1]
        original = match(offered,refs)
        assert original==k and n==projected and k!=n
        assert side['wire']==sha(b) and side['reference_turns']==[response['turn']]
        received = one(m for m in wire(response['turn'])['messages'] if isinstance(m['content'],list))
        assert match(received,refs)==projected
        # Wrong two images with the original historical caption. Never send.
        spoofed = deepcopy(offered)
        spoofed['content'][1:3]=received['content'][1:3]
        assert offered['content'][0]==spoofed['content'][0]
        try:
            match(spoofed,refs)
        except AssertionError:
            pass
        else:
            raise AssertionError('accepted forged labelled picture')
        pending = seen.missing('actual_main')
        seen.acknowledge('actual_side',side['wire'],[source[original]])
        assert seen.missing('actual_main')==pending and source[original] in pending
        report['side'] = dict(caption_preserved_but_wrong_images_rejected=True,
            old_step=original,new_step=projected,actual_main_used_as_corruption=projected,
            old_rgb=refs[k]['check']['median_rgb'], new_rgb=f['check']['median_rgb'],
            old_packet_stamped_us_after_change=(refs[k]['capture_field_ns']-boundary['ns'])/1e3,
            old_control_input_ns=refs[k]['input_ns'], change_ns=boundary['ns'],
            first_submit_s_after_old_prep=(side['submitted_ns']-refs[k]['prepared_ns'])/1e9,
            submitted_s_after_new_prep=(side['submitted_ns']-f['prepared_ns'])/1e9,
            ready_s_after_next_preflight=(side['ready_ns']-t['preflight_ns'])/1e9,
            main_ack_after_secondary_s=(t['accepted_ns']-side['ready_ns'])/1e9,
            tools_remain_after_offer=[i for i in range(response['turn']+1,len(turns)+1)
                                      if 'read_review' in [x['function']['name'] for x in wire(i)['tools']]])
    if result['isolation']:
        r = one(x for x in ops.values() if x.get('receipt')=='interrupted')
        assert r['turn']==12 and r['first_finger']==[3,12]
        assert all(v in r['arguments'] for v in ('frame','xyz_m'))
        actual = json.loads(wire(13)['messages'][-1]['content'])['receipt']
        stated = json.loads(wire(12)['messages'][-2]['content'])['body']
        base = r['authorized_start']
        assert base==stated['eef'] and r['start_contact']==stated['contact_checks']
        assert actual['status']=='interrupted' and actual['physical_feedback']['actual_steps']==3
        def displacement(before,after):
            return [mm(y-x) for x,y in zip(before,after,strict=True)]
        assert [t for t in range(13,17) if 60 in turns[str(t)]['motion_images']]==[13,14,15,16]
        tools = {t['function']['name']:t['function'] for t in wire(12)['tools']}
        assert set(tools['move']['parameters']['properties']['frame']['enum'])=={
            'world','world_delta','current_tcp','snapshot_tcp'}
        assert wire(14)['messages'][0]['content'].find('past_view(index): [2, 21, 32]')>=0
        catalogue = json.loads(wire(14)['messages'][-1]['content'])
        assert catalogue['steps']==list(refs) and 63 not in refs
        for i in (14,15):
            assert json.loads(wire(i+1)['messages'][-1]['content'])['status']=='not_started'
        readback = [m for m in wire(9)['messages'] if m.get('tool_call_id')==
            one(runs(8)['tool_calls'])['id']]
        report['isolation'] = dict(pre_contact_eef_m=base, gap_m=stated['gap_m'],
            request=r['arguments'], intended_text=runs(12)['content'],available_frames=tools['move']['parameters']['properties']['frame']['enum'],
            earlier_rejection=json.loads(one(readback)['content'])['reason'],
            nominal_delta_mm=displacement(base,r['cmd']['xyz']),
            body_delta_mm=displacement(base,actual['body']['eef']),
            audit_tcp_delta_mm=displacement(r['tcp_start'],r['tcp_end']),
            terminal_eef_vs_audit_mm=displacement(actual['body']['eef'],r['tcp_end']),
            no_control_after_input=63, sample_clock_last=result['sample_count']+result['physical']['reset_steps'],
            sensor_steps=catalogue['steps'],past_view_indices=[2,21,32],already_in_wire=refs[60]['main_turns'],
            current_post_interrupt_dual=False, post_attempt_cost=sum(turns[str(i)]['charged'] for i in range(13,17)))
    return report


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    result = {Path(r).name:inspect_bundle(Path(r),Path(sys.argv[1])) for r in sys.argv[2:]}
    (Path(os.environ['R04_OUTPUT'])/'result.json').write_text(json.dumps(result,indent=2))
    for k,r in result.items():
        print(k,'min z lower bounds mm',[x['min_pad_above_top_bound_mm'] for x in r['closures']])
