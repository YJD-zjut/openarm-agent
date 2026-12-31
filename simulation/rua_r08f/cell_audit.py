"""Read-only SF063 attribution and offline cell semantics. No sensor or actuator.

Re-evaluate sealed, fully logged cells against *immutable replies only*. Never
construct a robot or an owner. Stop if any replay requests a different argument.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

from .cell import Cell
from .episode_check import run_dir, issued
from .ledger import check, digest, lines
from rua_r05.exchanges import panda, unique
from r03c import program


def compare_cell(cid,args,transcript):
    variants=[]
    for echo in (False,True):
        results=[]
        for stream in (False,True):
            pending=iter(transcript)
            calls=[]
            def read(name,supplied):
                item=next(pending)
                check((name,supplied)==(item['tool'],item['args']),'changed subcall')
                calls.append(item['cid'])
                return deepcopy(item['answer'])

            opts=dict(output_alias=True,echo_value=echo)
            if stream:
                c=Cell(cid,{},monotonic()+15,lambda *a,**kw:None,**opts)
                try:
                    for char in json.dumps(args):c.feed(char)
                    check(not calls,'early RPC')
                    v=c.finish(cid,args,read)
                finally:c.cancel()
            else:
                v=program(args['code'],{},read,monotonic()+15,**opts)
            check(calls==[item['cid'] for item in transcript],'missing subcall')
            results.append(v)
        check(results[0]==results[1],'stream / serial disagreement')
        variants.append(results[0])
    return variants


def audit():
    root=run_dir('SF063')
    dest=Path(__file__).parent/'F063'
    idx={k:v for v,k in (r.split('  ',1) for r in (dest/'originals.sha256').read_text().splitlines())}
    def fixed(p):
        f=root/p
        check(digest(f)==idx[f'{root.name}/{p}'],'not frozen: '+p)
        return f
    ev=lines(fixed(next(root.glob('?'*32+'.jsonl')).name))
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'],'incomplete')
    ops=lines(fixed('control/audit.jsonl'))
    refs=panda(ev,ops)
    resolve,intent,result=issued(ev)
    replies=unique([a for a in ev if a['kind']=='receipt'],'call_id')
    commits=[a for a in ev if a['kind']=='runtime_call' and a['stage']=='committed' and a['tool']=='workspace']
    dispatch=unique([a for a in ev if a['kind']=='dispatch'],'execution')
    rows=[]
    for co in commits:
        cid=co['cid']
        turn,chain=resolve(cid)
        check(chain==[cid],'workspace nesting')
        response=json.loads(fixed(f'{turn}.response').read_bytes())
        fn,=response['choices'][0]['message']['tool_calls']
        check(fn['id']==cid and fn['function']['name']=='workspace','origin')
        args=json.loads(fn['function']['arguments'])
        check(args==intent[cid]['args'] and 'saved' not in args['code'],'source')
        msgs=json.loads(fixed(f'{turn+1}.wire').read_bytes())['messages']
        v,=[json.loads(m['content']) for m in msgs if m.get('tool_call_id')==cid]
        v=v.get('receipt',v)
        raw=replies[cid]['result']
        check(v['output']==raw['output'] and v['components']==raw['components'],'changed feedback')
        seal,=[e for e in ev if e['kind']=='stream_end' and e['turn']==turn]
        cells=[a for a in ev if a['kind']=='stream_cell' and a['cid']==cid]
        first=cells[0]
        gate,=[a for a in cells if a['phase']=='admitted']
        check(first['prefix'] and first['outcome']=='yield' and cells[-1]['phase']=='closed','lifecycle')
        check(first['host_ns']<=seal['completed_ns']<=seal['collected_ns']<=co['host_ns']<=gate['host_ns'],'order')
        record=[]
        executed=[]
        for kid in raw['components']:
            sub=kid['call_id']
            check(resolve(sub)==(turn,[cid,sub]),'not direct child')
            x=intent[sub]
            ans=replies[sub]['result']
            key=kid['execution']
            check(kid['tool']==x['tool'] and kid['status']==result[sub]['status']==ans['status'],'receipt')
            check(gate['host_ns']<=x['wall_ns']<=replies[sub]['wall_ns']<=cells[-1]['host_ns'],'time')
            if key:
                check(refs[key]['call_id']==sub and x['wall_ns']<=dispatch[key]['wall_ns']<=replies[sub]['wall_ns'],'dispatch')
                executed.append(key)
            # The parent receives a public observation response, not a file
            # path or a privileged LED / physical evaluator label.
            # r01_a11.actor adds this public frame annotation after logging
            # the child receipt. Its presence is checked by the stopped cell.
            if kid['tool']=='move' and 'resolved' in ans:
                ans=dict(ans,original_move=x['args'],resolved_frame='world point m, orientation xyzw')
            if kid['tool']=='observe':
                ans={k:ans[k] for k in ('status','snapshot_id','body')}
            record.append(dict(tool=x['tool'],args=x['args'],cid=sub,answer=ans))
        old,new=compare_cell(cid,args,record)
        check(old==v['output'],'cannot reproduce original cell value')
        after=new.get('result')
        if turn==36:
            check(after==record[0]['answer'] and 'world_m' in after,'missing surface receipt')
        if turn==37:
            check(len(record)==1 and old==new and old['stop']['status']=='interrupted','unsafe continuation')
        row=dict(turn=turn,outer=cid,key=args['key'],source=args['code'],seal_ns=seal['completed_ns'],
                 yield_lead_ms=(seal['completed_ns']-first['host_ns'])/1e6,
                 admit_after_ms=(gate['host_ns']-seal['completed_ns'])/1e6,
                 children=v['components'],executions=executed,
                 first_return_turn=turn+1,observed_parent_status=v['status'],
                 body_on_wire=bool(v.get('body')),original_output_keys=list(old),
                 was_null=old==dict(result=None),new_result_keys=list(after) if isinstance(after,dict) else None,
                 echo_value_hash=sha256(json.dumps(new,sort_keys=True).encode()).hexdigest())
        if turn==36:row['measured_child_world_m']=after['world_m']
        rows.append(row)
    check([r['turn'] for r in rows]==list(range(32,38)),'coverage')
    check(len(set(k for row in rows for k in row['executions']))==5,'physical gestures')
    import mujoco as mj
    m=mj.MjModel.from_xml_path(str(fixed('actual.xml')))
    a=ops[-1]
    check(rows[-1]['executions']==[a['receipt']['execution']] and a['receipt']['status']=='interrupted','latch')
    pairs=sorted(set((u,v) for step,sub,time_s,cs in a['samples'] for u,v,_ in cs))
    check(pairs==[(15,17)],'other contact')
    bodies=[dict(id=n,body=m.body(n).name,collision=[m.geom(g).name for g in range(m.ngeom)
        if m.geom_bodyid[g]==n and (m.geom_contype[g] or m.geom_conaffinity[g])]) for n in pairs[0]]
    return dict(run=root.name,cells=rows,first_contact=a['receipt']['first'],contact_bodies=bodies,
                scope='The variant changes only program output against immutable subcall replies. No actuator, new request or inference of behavioral effect.')


if __name__=='__main__':
    print(json.dumps(audit(),allow_nan=False,indent=1))
