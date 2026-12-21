"""Run inside the school-side archive. Read-only check; never execute late completions."""
from pathlib import Path
from collections import Counter
import json,time,os
from rua_r04a.reconcile import read,catalog,classify
root=Path(os.environ['R04_OUTPUT'])
todo={'RB03B':'13G1','RB32D':'15G3','RB43A':'16G0'}
while todo:
    for tag,suffix in list(todo.items()):
        client=root/tag
        name='R04M-SVC'+suffix
        server=root.parent/name
        if not (root/(name+'.exit')).exists():continue
        try:
            ev=read(client/'events.json')
            assert ev['termination']=='delivery_unknown'
            index=catalog(server)
            assert len(index)==len(ev['requests'])
            turns=[]
            for i in range(len(index)):
                req=read(client/f'{i}.request.json')
                rep=read(client/f'{i}.response.json')
                kind=classify(index,req,rep)
                f=index[rep['client_request_id']]
                actual=read(f.with_suffix('.response'))
                turns.append(dict(turn=i,bridge=f.stem,delivery=kind,usage=actual.get('usage')))
            assert len(set(r['bridge'] for r in turns))==len(index)
            assert all(t['delivery']=='received_model_reply' for t in turns[:-1])
            assert turns[-1]['delivery'].startswith('server_only_')
            result=dict(tag=tag,termination=ev['termination'],simulation_s=ev['sim_s'],turns=turns)
            with (root/(tag+'.audit.json')).open('x') as dst:json.dump(result,dst,indent=2)
            print(tag,Counter(r['delivery'] for r in turns),flush=True)
        except Exception as err:
            print(tag,'unresolved',repr(err),flush=True)
        del todo[tag]
    if todo:time.sleep(60)
