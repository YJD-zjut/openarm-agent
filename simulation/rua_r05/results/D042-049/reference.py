"""Separate what the model saw from what actually happened during generation."""
import json,sys
from hashlib import sha256
from pathlib import Path
from rua_r05.signal_history import check,one
from r04b_live import ABSOLUTE, TASK
import numpy as np

def audit(z,base):
    root=base/z['run']
    def read(name):
        data=(root/name).read_bytes()
        check(sha256(data).hexdigest()==z['hashes'][name],name)
        return data
    es=list(map(json.loads,read(one(root.glob('?'*32+'.jsonl')).name).splitlines()))
    intent=one(e for e in es if e['kind']=='transport')
    first=one(e for e in es if e['kind']=='first_return')['state']
    lift=np.array(intent['reference']['eef'])
    def dx(pos):return float((pos[0]-lift[0])*1000)
    out=[]
    for i,e in enumerate(e for e in es if e['kind']=='consume_revision'):
        packet=e['result']['packet']
        n=packet['epoch']
        w=json.loads(read(f'{n}.wire'))
        system,user,view=w['messages']
        check(user['content']==TASK,'task')
        if not i:continue  # first review has no post-transfer feedback
        check(w['tools'][0]==ABSOLUTE,'absolute tool contract')
        context=json.loads(system['content'][system['content'].index('{"lift_tcp"'):])
        check(context['lift_tcp']==intent['reference']['eef'] and context['after_first']==first['eef']
              and context['first_return_step']==first['steps'] and context['observe_calls_since_return']==i
              and packet['prior']==intent['delta'],'visible references')
        src=packet['source']
        observed=json.loads(one(v for v in view['content'] if v['type']=='text')['text'])
        data=root/src['file']
        check(src['evidence']=='sha256:'+sha256(data.read_bytes()).hexdigest(),'capture')
        with np.load(data,allow_pickle=False) as frame:
            check(np.array_equal(observed['eef'],frame['eef']) and observed['time']==float(frame['time']),'pictured eef')
        cid,action,args=packet['call']
        out.append(dict(turn=n,frame=src['step'],consume_step=e['state']['steps'],
            visible_requested_x_mm=1000*packet['prior'][0],visible_first_x_mm=dx(context['after_first']),
            visible_latest_x_mm=dx(observed['eef']),offline_consume_x_mm=dx(e['state']['eef']),
            action=action,requested_total_m=args.get('total_offset_from_lift_m')))
    return dict(tag=z['tag'],after_observe=out)
if __name__=='__main__':
    print(json.dumps([audit(z,Path(sys.argv[1])) for z in
        json.loads(Path(__file__).with_name('results.json').read_bytes())],indent=2,allow_nan=False))
