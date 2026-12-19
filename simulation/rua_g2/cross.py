"""Run from Scientist simulation directory. No writer, service or physics."""
import base64,gzip,hashlib,io,json,re
from pathlib import Path
from copy import deepcopy
import numpy as np
from PIL import Image
from r03g2_test import fake,START
from r03b_batch import paired

if not __debug__:
    raise RuntimeError('assertions required')


def raw(tag,name):
    p = Path('r03c_data')/tag
    manifest = json.loads((p/'files.json').read_bytes())
    if name.endswith('.wire'):
        b = re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:(p.parent/(m[1].decode()+'.b64')).read_bytes(),
                   (p/(name+'.refs')).read_bytes())
    elif name.endswith(('.npz','.xml')):
        b = gzip.decompress((p/(name+'.gz')).read_bytes())
    else:
        b = (p/name).read_bytes()
    assert hashlib.sha256(b).hexdigest()==manifest[name]
    return b


def trace(response,events,audit):
    call, = response['choices'][0]['message']['tool_calls']
    f,cid = call['function'],call['id']
    def one(kind,**filters):
        e, = [x for x in events if x['kind']==kind and all(x.get(k)==v for k,v in filters.items())]
        return e
    w = one('workspace_request',call_id=cid)
    assert (w['tool'],w['args'])==(f['name'],json.loads(f['arguments']))
    receipt = one('receipt',call_id=cid)['result']
    key = receipt['execution']
    execution = one('execution',id=key)
    act = one('decision',id=execution['decision'])['intent']
    cmd = one('dispatch',execution=key)['cmd']
    row, = [r for r in audit if r['receipt']['execution']==key]
    assert act['call_id']==cid and act['state_id']==w['state_id']
    assert row['cmd']==cmd and cmd['xyz']==act['args']['xyz_m']
    assert row['receipt']['status']==receipt['status'] and row['end']==receipt['steps']
    assert np.array_equal(np.subtract(cmd['xyz'],row['end46']['eef']),receipt['target_minus_actual_world_m'])
    return dict(tool=f['name'],args=w['args'],inner=act['name'],cmd=cmd,actual=row['end46']['eef'],
                terminal_step=row['end'],segment_steps=row['receipt']['steps'],first=row['receipt']['first'],
                status=receipt['status'],stop_confirmed=row['receipt']['stop_confirmed'])


def gs20():
    get = lambda k:raw('GS20',k)
    e = list(map(json.loads,get(next(Path('r03c_data/GS20').glob('?'*32+'.jsonl')).name).splitlines()))
    r = json.loads(get('13.response'))
    a = list(map(json.loads,get('control/audit.jsonl').splitlines()))
    assert hashlib.sha256(get('actual.xml')).hexdigest()==json.loads(Path('r03c_data/GS07/files.json').read_bytes())['actual.xml']
    print('GS20',trace(r,e,a))
    for fault in ('intent','dispatch','receipt','actual'):
        b,t = deepcopy(a),deepcopy(r)
        if fault=='intent':t['choices'][0]['message']['tool_calls'][0]['function']['name']='move'
        if fault=='dispatch':b[-1]['cmd']['xyz'][0]+=1
        if fault=='receipt':b.append(deepcopy(b[-1]))
        if fault=='actual':b[-1]['end46']['eef'][0]+=1
        try:trace(t,e,b)
        except (AssertionError,ValueError):continue
        raise AssertionError(fault)
    print('intent/dispatch/duplicate/actual negative controls rejected')


def detail():
    h = json.loads(raw('GS01','42.wire'))['messages']
    s = fake()
    s.history = [dict(role='user',content='')]*116+h[4:]
    s.unknown = False
    s.current = lambda:START
    w = s.indexed(dict(messages=[dict(role='system',content='')]))
    for i in (117,118):
        assert str(i) in w['messages'][0]['content']
        assert paired(s.history,i)==s.history[i+2]
        r = s.actor('monitor'+str(i),'recall',dict(index=i))
        assert r['status']=='read' and s.extra['content'][1:]==s.history[i+2]['content']
        payload = json.loads(s.history[i]['content'])
        packet = np.load(io.BytesIO(raw('GS01',str(payload['packet'])+'.npz')))
        assert int(packet['capture_ns'])==payload['capture_ns'] and str(packet['camera'])==payload['camera']
        x,y = payload['origin_native']
        png = base64.b64decode(s.extra['content'][-1]['image_url']['url'].split(',')[1],validate=True)
        assert np.array_equal(packet['rgb'][y:y+384,x:x+384],np.asarray(Image.open(io.BytesIO(png))))
        print('local recall',i,payload['packet'],hashlib.sha256(png).hexdigest())
    s.history[117],s.history[118]=s.history[118],s.history[117]
    try:paired(s.history,117)
    except ValueError:print('swapped receipts rejected')
    else:raise AssertionError('swapped receipts')


if __name__=='__main__':
    gs20()
    detail()
