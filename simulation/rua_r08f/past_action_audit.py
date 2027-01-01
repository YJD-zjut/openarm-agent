"""Rebuild every optional past-action quotation from two independently sealed inputs."""
import json,sys
from pathlib import Path
from .approach_review import sealed
from .episode_check import check,digest,run_dir,lines
from .past_action import PreviousAction, signed


def audit(tag):
    root=run_dir(tag)
    index=sealed(root,Path('rua_r08f')/tag[1:])
    ledger,=root.glob('?'*32+'.jsonl')
    ev=lines(index(ledger.name))
    check(ev[-1]['kind']=='end','unfinished')
    cursor=PreviousAction()
    delivered={}
    marked={}
    reports=[]
    projection=source=None
    for e in ev:
        kind=e['kind']
        cursor.event(kind,e['id'],e)
        if kind=='past_action':
            check(projection is None and cursor.note,'orphan projection')
            projection=e
        if kind=='past_action_source':
            check(cursor.note and e['task']==cursor.goal and e['execution']==cursor.note['execution']
                  and e['call_id']==cursor.last[0] and e['source']==cursor.note['source_wire']
                  and e['comment_sha']==signed(cursor.note['comment']),'past quote')
            check(e['execution'] not in marked and e['source'] in delivered,'duplicate source')
            marked[e['execution']]=e
        if kind=='preflight':
            p=e
            file=index(str(p['turn'])+'.wire')
            check(digest(file)==p['wire'],'input hash')
            w=json.loads(file.read_bytes())
            printed=[i for i,m in enumerate(w['messages']) if m.get('role')=='user'
                     and str(m.get('content','')).startswith('History for this goal only. An assistant comment')]
            expected=bool(projection and projection['selected'])
            check(printed==([len(w['messages'])-1] if expected else []),'unexpected quotation')
            if projection:
                m=projection['view']
                n=marked[m['execution']]
                t=delivered[n['source']]
                check(t<p['turn'] and m['goal']==cursor.goal,'stale')
                first=dict(w,messages=w['messages'][:-1]) if expected else w
                again,meta=cursor.render(first)
                check(meta==m and (not expected or (again==w and p['expected']==projection['prompt'])),'wire mismatch')
                record=dict(goal=m['goal'],turn=p['turn'],wire=p['wire'],source_turn=t,
                        source=n['source'],selected=expected,call_id=m['call_id'],execution=m['execution'],
                        comment=cursor.note['comment'],boundary=cursor.note['body'],view_sha=m['view_sha'])
                reports.append(record)
                projection=None
        if kind=='delivery':
            check(e['wire']==p['wire'],'wrong delivery')
            if not e['accepted_response']:continue
            delivered[p['wire']]=p['turn']
            cursor.accepted(w)
            if reports and reports[-1]['turn']==p['turn']:
                a=json.loads(index(str(p['turn'])+'.response').read_bytes())
                m=a['choices'][0]['message']
                reports[-1].update(received=True,next_tools=[v['function']['name']
                        for v in m.get('tool_calls') or []],statement=m.get('content'))
    check(not projection,'pending view')
    return dict(run=root.name,tag=tag,ledger=digest(ledger),bound_sources=len(marked),
                projected=sum(e['selected'] for e in reports),
                received=sum(e['selected'] and e.get('received',False) for e in reports),
                unavailable=sum(e['kind']=='past_action_missing' for e in ev),rows=reports,
                scope='Public conversation only. Does not establish attention or physical success.')


if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1]),indent=1,ensure_ascii=False,allow_nan=False))
