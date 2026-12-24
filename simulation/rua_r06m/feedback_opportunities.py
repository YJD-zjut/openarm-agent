"""Offline placement feedback opportunities, grouped by model decision, not point."""
from pathlib import Path
from math import isfinite, dist
from hashlib import sha256
import json
import sys

def checked_points(name, args, receipt):
    if receipt.get('error'):
        return []
    if (receipt.get('executed') is not False or 'dispatch_authorization' not in receipt
        or receipt['dispatch_authorization'] is not None
        or receipt['snapshot_id'] != args['snapshot_id']):
        raise ValueError('preview contract')
    if name == 'check_placement':
        requests = [dict(frame='base_xy', x_m=args['x_m'], y_m=args['y_m'])]
        rows = [dict(base_xy_m=receipt['geometry']['requested_xy'],
                     nominal_clear=receipt['nominal_route_found'], checks=receipt['checks'],
                     relative_geometry=receipt.get('relative_geometry'))]
    else:
        requests, rows = args['points'], receipt['rows']
    points = []
    for index, (p, row) in enumerate(zip(requests, rows, strict=True)):
        if name == 'placement_probes' and row['request'] != p:
            raise ValueError('row identity')
        if 'error' in row:
            points.append(dict(index=index,error=row['error']))
            continue
        xy = [p['x_m'],p['y_m']]
        if p['frame'] == 'base_offset':
            xy = [v+t for v,t in zip(xy,receipt['base_tcp_m'][:2],strict=True)]
        elif p['frame'] != 'base_xy':
            raise ValueError('frame')
        if xy != row['base_xy_m'] or not all(isfinite(v) for v in xy):
            raise ValueError('coordinate mismatch')
        g = row.get('relative_geometry') or {}
        band = g.get('nominal_radial_bounds')
        if band:
            if abs(dist(xy,band['shoulder_xy_m'])-band['requested_radius_m'])>1e-10:
                raise ValueError('inconsistent radial data')
        points.append(dict(index=index,xy=xy,clear=row['nominal_clear'],
                           stages=[x['result'] for x in row['checks']],
                           margin=g.get('high_low_wrist_bound_margin_m'),radial=band))
    return points

def opportunities(groups):
    # Only compare adjacent model decisions. An intervening action or missing
    # receipt leaves the comparison unassigned. Never chain siblings.
    links=[]
    for t, current in groups.items():
        for a in groups.get(t-1,[]):
            if not a.get('state') or a['state'][-1] is None:
                continue
            for b in current:
                if a['state']!=b.get('state') or a['next_sha']!=b['input_sha']:
                    continue
                for x in a['points']:
                    for y in b['points']:
                        if 'xy' not in x or 'xy' not in y:
                            continue
                        links.append(dict(turn=t,prior=[a['id'],x['index']],later=[b['id'],y['index']],
                            distance_m=dist(x['xy'],y['xy']),same_stages=x['stages']==y['stages'],
                            prior_radial=x['radial'] is not None,
                            rejected_to_clear=x['clear'] is False and y['clear'] is True))
    return links

def report(root):
    groups={}
    seen=set()
    for path in sorted(root.glob('*.response.json'),key=lambda p:int(p.name.split('.')[0])):
        t=int(path.name.split('.')[0])
        raw=path.read_bytes()
        choices=json.loads(raw).get('choices') or []
        if not choices:
            continue
        choice,=choices
        for call in choice['message'].get('tool_calls') or []:
            name=call['function']['name']
            if name not in ('check_placement','placement_probes'):
                continue
            cid=call['id']
            if not cid or cid in seen:
                raise ValueError('ambiguous identity')
            seen.add(cid)
            entry=dict(id=cid,name=name,response_sha=sha256(raw).hexdigest(),
                       input_sha=sha256((root/f'{t}.request.json').read_bytes()).hexdigest(),
                       status='next_input_missing')
            groups.setdefault(t,[]).append(entry)
            path2=root/f'{t+1}.request.json'
            if not path2.exists():
                continue
            data=path2.read_bytes()
            entry['next_sha']=sha256(data).hexdigest()
            messages=json.loads(data)['messages']
            matches=[m for m in messages if m['role']=='tool' and m.get('tool_call_id')==cid]
            if not matches:
                entry['status']='not_present'
                continue
            msg,=matches
            result=json.loads(msg['content'])
            if result.get('error'):
                entry['status']=result['error']
                continue
            args=json.loads(call['function']['arguments'])
            state=[result[k] for k in ('snapshot_id','operation_number','sim_s')]
            if not state[0] or type(state[1])!=int or not isfinite(state[2]):
                raise ValueError('state')
            entry.update(state=state,status='present',points=checked_points(name,args,result))
    links=opportunities(groups)
    summary=dict(decisions=len(groups),adjacent_decision_pairs=len({l['turn'] for l in links}),
                 point_pairs=len(links),prior_radial_pairs=sum(l['prior_radial'] for l in links),
                 rejected_to_clear_turns=sorted({l['turn'] for l in links if l['rejected_to_clear']}))
    return dict(run=root.name,summary=summary,groups=groups,links=links,
        scope='Client next inputs only. Later point must itself have a matching result. No service delivery, intent, causal, execution or task claim.')

def controls():
    p=dict(frame='base_offset',x_m=.125,y_m=0.)
    q=dict(frame='base_xy',x_m=.25,y_m=.25)
    args=dict(snapshot_id='s',points=[p,q])
    r=dict(executed=False,dispatch_authorization=None,snapshot_id='s',base_tcp_m=[.25,.25,.1],
           rows=[dict(request=k,base_xy_m=[x,.25],checks=[],nominal_clear=ok)
                 for k,x,ok in [(p,.375,False),(q,.25,True)]])
    points=checked_points('placement_probes',args,r)
    a=dict(id='a',state=['s',1,2.],next_sha='next',points=points)
    b=dict(a,id='b',input_sha='next')
    assert not opportunities({1:[a,b]})
    assert len(opportunities({1:[a],2:[b]}))==4
    for change in (dict(state=['s',2,2.]),dict(state=['t',1,2.]),dict(state=['s',1,3.]),dict(input_sha='other')):
        assert not opportunities({1:[a],2:[dict(b,**change)]})
    assert not opportunities({1:[a],3:[b]})
    for change in (dict(rows=r['rows'][::-1]),dict(rows=r['rows'][:1]),dict(executed=True),
                   dict(dispatch_authorization='plan'),dict(base_tcp_m=[0,0,0])):
        try:
            checked_points('placement_probes',args,dict(r,**change))
        except ValueError:
            continue
        raise AssertionError(change)

if __name__=='__main__':
    controls()
    data=report(Path(sys.argv[1]))
    Path('report.json').write_text(json.dumps(data,indent=2,allow_nan=False))
    print('synthetic controls passed',data['summary'])
