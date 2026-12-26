"""Scientist offline timing/identity cross-check of Monitor's recorded SWATCH tasks."""
import json
import subprocess
import sys

from rua_r06.reconcile import check


def review(repo):
    def read(path):
        return subprocess.check_output(['git','-C',repo,'show',
            'c370ee53:research/r06_monitor/M06-SWATCH/'+path])
    def lines(path):
        return list(map(json.loads,read(path).splitlines()))
    root='M05-R06SWATCH3/'
    run=json.loads(read(root+'result.json'))
    records=json.loads(read(root+'records.json'))
    tools=lines(root+'tools.jsonl')
    move,=[t for t in tools if t['name']=='execute_grasp_attempt']
    reads=[t for t in tools if t['name']=='read_region_watch']
    rows=run['final']['rows']
    check(len(rows)==len(records)==len({r['request_id'] for r in records})==17,'count')
    check(len({r['query_id'] for r in rows})==len(rows),'repeated query')
    for x,r in zip(rows,records):
        check(r['delivered'] and x['archive']['reference']==run['final']['reference'],'source')
        check(x['capture_ns']<=x['published_ns']<=x['inference_start_ns']<=r['start_ns']
              <=r['end_ns']<=x['inference_end_ns']<=x['available_ns'],'time')
    overlaps=[x['query_id'] for x in rows if move['start']<x['available_ns']<move['end']]
    check(overlaps==run['overlap'] and run['selected'] in rows,'overlap')
    check(reads[0]['start']>move['end'],'first read')
    before=[sum(x['available_ns']<=t['start'] for x in rows) for t in reads]
    calls=lines('M01-R06SWITCH1/calls.jsonl')
    sources=[r for c in calls if c['tool']=='read_region_watch' for r in c['result']['rows']]
    old,new=sources
    check(old['capture_sim_s']==new['capture_sim_s'] and old['state_id']!=new['state_id']
          and old['archive']['reference']!=new['archive']['reference'],'switched identity')
    checks=[c for c in calls if c['tool']=='read_semantic_regions']
    for c,x,why in zip(checks,[old,new,new],['subscription_replaced',None,'subscription_ended'],strict=True):
        res=c['result']
        rec=res['recency']
        check(res['query_id']==x['query_id']==c['args']['query_id'] and
              rec['reference']==x['archive']['reference'] and rec['age_sim_s']==0
              and rec['invalidated_by']==why and rec['historical']==(why is not None)
              and rec['action_authorization'] is None and rec['executed'] is False,'recency')
    def entry(path):
        return json.loads(subprocess.check_output(['git','-C',repo,'show',
            'fd20437:research/r06_monitor/M06-SWATCH/I01-R06WENTRY1/'+path]))
    schemas=entry('schemas.json')
    check(len(schemas)==6 and {s['layout'] for s in schemas}=={'single','pair'}
          and len({(s['layout'],s['count']) for s in schemas})==6
          and all(s['count'] in (0,1,7) and s['base']==35 and s['extended']==42
                  and len(set(s['added']))==7 and s['added']==schemas[0]['added']
                  for s in schemas),'reported layouts')
    result=entry('result.json')
    ids=result['ids']
    requests=entry('client-records.json')
    check(len(set(ids))==2 and ids==[r['request_id'] for r in requests]
          and all(r['delivered'] for r in requests),'service identities')
    item,explicit=result['item'],result['explicit']
    rec=explicit['recency']
    check(item['query_id']==explicit['query_id'] and
          item['archive']['reference']==rec['reference']==run['final']['reference']
          and item['archive']['revision']==rec['revision']
          and not rec['new_capture'] and rec['action_authorization'] is None
          and rec['executed'] is False,'archived source')
    return dict(entry_requests=len(ids),available_during_tool=len(overlaps),available_before_reads=before,
                components=[x['components'] for x in sources],same_sim_time=True)


if __name__=='__main__':
    print(json.dumps(review(sys.argv[1])))
