"""Second pass. Compare actual control inputs, not argument names."""
import json, os, sys
from pathlib import Path
from rua_r07bm.cross import ledger, rows
from rua_r07m.panda import one, sha
from .west_review import flat


def study(root,tags):
    groups={}
    for tag in tags:
        folder=root/tag
        name,b,manifest,reg,ev,h=ledger(tag,folder)
        clock=rows(b['clock.jsonl'])
        ops=rows(b['control/audit.jsonl'])
        inputs={x['step']:x['u'] for x in clock if x['kind']=='input'}
        records=[e for e in clock if e['kind']=='input']
        assert len(inputs)==len(records)
        assert list(inputs)==list(range(ops[0]['end']+1,ops[-1]['end']+1))
        info=dict(run=name,source=reg['source'],unknown=h[-1]['unknown'],end=h[-1]['locked'],
                  key_count=len(inputs),start=min(inputs),commands=[o['cmd'] for o in ops],
                  actions=[o['action']for o in ops])
        j,=[i for i,o in enumerate(ops) if o['action']=='release']
        lo=ops[j]['start']
        hi=ops[j]['end']
        info.update(release_at=lo,release_end=hi,prefix_inputs=sha(flat([v for k,v in inputs.items()if k<=lo])),
                    release_inputs=[v for k,v in inputs.items() if lo<k<=hi],input_all=sha(flat(list(inputs.values()))))
        if reg['source']=='autonomous':
            row=ops[j]
            item=one(x for x in ev['execution'] if x['id']==row['receipt']['execution'])
            cid=one(x['intent']['call_id']for x in ev['decision']if x['id']==item['decision'])
            for n in range(1,len(ev['delivery'])+1):
                reply=json.loads(b[f'{n}.response'])
                proposals=reply['choices'][0]['message'].get('tool_calls') or []
                if not any(x['id']==cid for x in proposals):continue
                wire=json.loads(b[f'{n}.wire'])
                fn=one(x['function'] for x in wire['tools'] if x['function']['name']=='gripper')
                info.update(offered_gripper=fn,request=n,tool_call=one(x for x in proposals if x['id']==cid))
            assert 'offered_gripper' in info
            if ev['research_followup']:
                new=one(ev['research_followup'])
                later=[x['turn']for x in ev['preflight'] if x['wall_ns']>new['wall_ns']]
                offered=[]
                for n in later:
                    f=json.loads(b[f'{n}.wire'])
                    offered.append(dict(turn=n,task=new['task'] in json.dumps(f['messages'],ensure_ascii=False),
                                        tools=[a['function']['name']for a in f['tools']]))
                info['later']=offered
        print(tag,lo,hi,info['prefix_inputs'][:9],info['input_all'][:9],info.get('request'),flush=True)
        groups[tag]=info
    return groups


if __name__=='__main__':
    info=study(Path(sys.argv[1]),sys.argv[2:])
    Path(os.environ['R04_OUTPUT'],'input.json').write_text(json.dumps(info,indent=2))
