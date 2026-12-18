"""Replay original and candidate adapters on the same archived data. Offline only."""
import hashlib,json,subprocess,tempfile,sys,importlib.util
from pathlib import Path
from copy import deepcopy

REV='ba31f6232c81ea8e72767db0ca4c138dc406e310'

def blob(name):
    return subprocess.check_output(['git','show',REV+':simulation/'+name])

def replay(local):
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'r03d_profile.py'
        f.write_bytes(blob(f.name))
        if not local:
            pkg=f.parent/'rua_perception'
            pkg.mkdir()
            (pkg/'__init__.py').touch()
            (pkg/'body_profile.py').write_bytes(blob('rua_perception/body_profile.py'))
            sys.path.insert(0,tmp)
        spec=importlib.util.spec_from_file_location('jointest',f)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result={}
        for case in ('D05','D10','D11','D12','D13'):
            root='r03c_data/'+case+'/'
            manifest=json.loads(blob(root+'files.json'))
            def read(name):
                raw=blob(root+name)
                assert hashlib.sha256(raw).hexdigest()==manifest[name]
                return list(map(json.loads,raw.splitlines()))
            ledger,=[k for k in manifest if len(k)==38 and k.endswith('.jsonl') and '/' not in k]
            events=read(ledger)
            trace=read('evaluation/trace.jsonl')
            for e in events:
                if e['kind']!='receipt' or not e['result'].get('execution'):continue
                r=e['result']
                eff,=[x for x in events if x['kind']=='effect' and x['execution']==r['execution']]
                assert eff['result']=={k:v for k,v in r.items() if k not in ('body','step_scope')}
                assert r['body']['id']==ledger[:-6]+str(r['operation_number'])
                response=module.join(r,eff)
                assert response['time_s']==trace[r['steps']-1]['state'][0]
                assert not response['control_authority']
                row=dict(case=case,step=r['steps'],native='accepted',rejected=[])
                try:module.panda_receipt(r)
                except (ValueError,KeyError) as error:row['native']=str(error)
                for key,value in [('id','foreign'+str(r['operation_number'])),('status','unknown'),
                                  ('steps',r['steps']+1),('time',r['body']['time']-.002)]:
                    wrong=deepcopy(r)
                    wrong['body'][key]=value
                    try:module.join(wrong,eff)
                    except ValueError:row['rejected'].append(key)
                result[r['execution']]=row
        return result

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    print(json.dumps(replay(sys.argv[1]=='candidate'),indent=2))
