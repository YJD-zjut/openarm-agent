"""Replay-only. Check the three representations of a motion duration against writer."""
import json,sys,collections
from r03f_evidence import events,root

def counts(tag):
    e=events(tag)
    a=list(map(json.loads,(root/tag/'control/audit.jsonl').read_bytes().splitlines()))
    writer={x['receipt']['execution']:x for x in a}
    if len(writer)!=len(a):raise ValueError('duplicate writer')
    result=collections.Counter()
    for x in e:
        if x['kind']!='receipt':continue
        r=x['result']
        p=r.get('physical_feedback')
        if not p:continue
        name=p['request']['name']
        if p['stop']=='unknown':
            result['unknown']+=1
            continue
        w=writer[r['execution']]
        scope=r.get('step_scope',{})
        n=w['end']-w['start']
        if (w['start']!=p['start_step'] or w['end']!=p['end_step'] or
            n!=p['actual_steps'] or w['end']!=r['body']['steps'] or
            n!=w['receipt']['steps'] or scope.get('session_total')!=w['end'] or
            scope.get('this_dispatch') not in (None,n)):
            result['conflict']+=1
        elif scope.get('this_dispatch') is None:result['missing_summary_'+name]+=1
        else:result['matched']+=1
    return result

if __name__=='__main__':
    print(sum((counts(tag) for tag in sys.argv[1:]),collections.Counter()))
