"""R07-A counterfactual callbacks on existing originals. No physics or inference."""
import base64
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tarfile

from rua_r06m.openarm_feed import OpenArmFeed
from .handoff import Capture, Handoff, contact_changes


def digest(b):
    return sha256(b).hexdigest()


def rows(b):
    return list(map(json.loads, b.splitlines()))


def rejects(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    raise AssertionError('accepted mismatched source or receipt')


def panda(root):
    # Its transitive legacy import reads ../../R01/a0/views.json at import time.
    cwd = Path.cwd()
    try:
        os.chdir(root.parent/'R01'/'a0')
        from rua_r06.state_replay import Window
    finally:
        os.chdir(cwd)
    data = root/'subset.tar.xz'
    archive = digest(data.read_bytes())
    assert archive == (root/'subset.sha256').read_text().split()[0]
    manifest = {s.split()[1]:s.split()[0] for s in (root/'originals.sha256').read_text().splitlines()}
    run = '8de830802ad044c99499c73d6fe66ac4'
    raw = {}
    with tarfile.open(data, 'r|xz') as tar:
        for m in tar:
            p = Path(m.name)
            if p.name not in ('28.wire','29.wire','30.wire') and not (
                    len(p.name)==38 and p.suffix=='.jsonl'):
                continue
            assert m.isfile() and m.name == run+'/'+p.name and p.name not in raw
            raw[p.name] = tar.extractfile(m).read()
            assert digest(raw[p.name]) == manifest[m.name]
    ledger, = [k for k in raw if k.endswith('.jsonl')]
    events = rows(raw[ledger])
    first, switch = [e for e in events if e['kind'] in ('current_user_task','research_followup')]
    old, new = [e for e in events if e['kind']=='sample' and e['source_index'] in (17,18)]
    before, after = [[x for x in events if x.get('snapshot') == e['snapshot_id']
                      and x['kind']=='observation'][0] for e in (old,new)]
    assert events.index(before)<events.index(old)<events.index(switch)<events.index(after)<events.index(new)
    assert old['state']['id']==new['state']['id']==switch['state_id']
    assert before['snapshot']!=after['snapshot'] and before['steps']==after['steps']==150
    assert old['hashes']==new['hashes'] and manifest[run+'/17.npz']==manifest[run+'/18.npz']
    pictures = {}
    for i in (28,29,30):
        f, = [e for e in events if e['kind']=='preflight' and e['turn']==i]
        wire = raw[str(i)+'.wire']
        assert f['wire']==digest(wire)
        imgs = [digest(base64.b64decode(part['image_url']['url'].split(',')[1], validate=True))
                for msg in json.loads(wire)['messages'] if isinstance(msg.get('content'),list)
                for part in msg['content'] if part['type']=='image_url']
        assert len(imgs)==f['images']
        pictures[i] = imgs
    # Only reorder completion, never modify original events or claim this happened.
    prior = Window()
    for e in (first,switch,before):
        prior.add(e)
    empty = prior.snapshot()[2]['frame']
    tied = Window()
    for e in (first,switch,after,before):
        tied.add(e)
    equal = tied.snapshot()[2]['frame']
    assert empty['source']==equal['source']==before['id']
    h = Handoff(run,'Panda','observation')
    a,b = [Capture(*h.origin,e['source_index'],o['id'],manifest[run+'/'+str(e['source_index'])+'.npz'],
                    role['id'],e['state']['id']) for e,o,role in ((old,before,first),(new,after,switch))]
    h.add(a)
    assert h.last_for(switch['id']) is None
    h.add(b)
    h.add(a)
    assert h.last_for(switch['id']) == b
    late = Handoff(*h.origin)
    late.add(b)
    late.add(a)
    assert late.last_for(switch['id'])==b
    current = h.read(a.source, task=switch['id'], state=switch['state_id'])
    assert current['same_recorded_state'] and not current['same_instruction']
    assert current['authorization'] is current['applicability'] is None
    rejects(h.add,replace(a,task=b.task))
    rejects(h.add,replace(a,source='renamed'))
    unknown = replace(b, task=None, source='unbound', ordinal=19)
    h.add(unknown)
    assert h.last_for(None) is None and h.last_for(switch['id'])==b
    return dict(run=run, archive_sha256=archive, ledger_sha256=digest(raw[ledger]), step=150,
                task_switch=switch['id'], old=asdict(a), new=asdict(b), old_sample=old['id'],
                new_sample=new['id'], image_wire_sha256=pictures, original_hashes=old['hashes'],
                npz_scope='manifest only, no 17/18 source npz inside this subset',
                counterfactual=dict(prior_window_empty=empty,prior_window_equal=equal,
                    candidate_empty=None,candidate_equal=b.source,old_read=asdict(a),
                    same_recorded_state=True,same_instruction=False,authorization=None))


def openarm(root):
    raw = (root/'stream.jsonl').read_bytes()
    log = rows(raw)
    reference, = {e['reference'] for e in log}
    assert len(log)==130 and all(i==e['revision'] for i,e in enumerate(log,1))
    def make():
        return OpenArmFeed(root,reference,['d415','d435'],lambda *a,**kw:None)
    # Worst-case slow consumer. The worker has not taken the replaceable slot yet.
    feed = make()
    feed.poll()
    feed.finish_publications()
    assert len(feed.log)==130 and feed.closed
    compact = []
    for a,b in zip(log[::2],log[1::2],strict=True):
        assert a['state_id']==b['state_id'] and a['contacts']==b['contacts']
        assert a['camera']=='d415' and b['camera']=='d435'
        assert a['captured_ns'] < b['captured_ns']
        compact.append((a['revision'],b['revision'],a['contacts']))
    transitions = list(contact_changes(compact))
    assert transitions and all(t[0]=='change' for t in transitions)
    both = [a for a,b,c in compact if all(c.values())]
    assert both and not any(compact[-1][2].values())
    for rev in (both[0],both[0],1):
        feed.request(rev,'explicit-'+str(rev)+'-'+str(feed.box.seq))
    explicit=[]
    for rev in (both[0],both[0],1):
        item = feed.box.take()
        src = item['source']
        actual = feed.observation(src,'d415')
        assert item['request'] and src['step']==rev and actual.body['state_id']==log[rev-1]['state_id']
        explicit.append([item['request'],src['step'],src['views']['d415']['evidence']])
        feed.box.finish(item['seq'],'fixture_read_only')
    auto = feed.box.take()
    assert auto and auto['request'] is None and auto['source']['step']==130
    feed.box.finish(auto['seq'],'fixture_read_only')
    assert feed.box.take() is None
    assert list(contact_changes([compact[0],compact[-1]])) == [('gap',2,129)]
    return dict(run=root.name,stream_sha256=digest(raw), checked=len(log),states=len(compact),
                both_d415=both,transitions=transitions,slow_consumer_last_only=auto['source']['step'],
                explicit=explicit, recovered_edges=[[log[j-1]['state_id'],log[k-1]['state_id']]
                    for _,j,k in transitions], scope='counterfactual scheduling, not recorded policy use')


def delta(root):
    c, = root.glob('*.context.jsonl')
    records = rows(c.read_bytes())
    h = Handoff(root.name,'OpenArm',c.stem)
    exposures = rows((root/'stream.jsonl').read_bytes())
    caps = []
    crossings = []
    for r in records:
        x,y = (exposures[i-1] for i in (r['source']['revision'],r['basis_revision']))
        assert x['state_id']==r['capture_state'] and y['state_id']==r['basis_state']
        assert x['reference']==y['reference']==r['source']['reference']
        assert x['published_ns']<=y['published_ns']<=r['as_of_ns']
        assert y['contacts']==r['sampled_contacts'] and r['held'] is r['current_pose'] is None
        if x['contacts']!=y['contacts']:
            crossings.append([r['cursor'],x['revision'],y['revision']])
        cap = Capture(*h.origin,r['cursor'],str(r['cursor']),
                      digest(json.dumps(r,sort_keys=True).encode()),None,r['capture_state'])
        caps.append(cap)
        h.add(cap)
    # Separate counterfactual consumer. A send or an error never calls acknowledge.
    h.acknowledge('side','copy',caps)
    assert not h.missing('side') and len(h.missing('fixture_main'))==18
    windows = []
    for turn in (6,13):
        data = (root/f'{turn}.request.json').read_bytes()
        response = json.loads((root/f'{turn}.response.json').read_bytes())
        assert response['synthetic']
        call, = json.loads((root/f'{turn-1}.response.json').read_bytes())['choices'][0]['message']['tool_calls']
        msg, = [m for m in json.loads(data)['messages'] if m.get('tool_call_id')==call['id']]
        ret = json.loads(msg['content'])
        chunk = ret['motion_context']['rows']
        assert all(records[r['cursor']-1]==r for r in chunk)
        got = [caps[r['cursor']-1] for r in chunk]
        for _ in range(2):
            h.acknowledge('fixture_main',digest(data),got)
        rejects(h.acknowledge,'fixture_main',digest(data),[replace(got[0],source='forged')])
        missing = [r.ordinal for r in h.missing('fixture_main')]
        windows.append(dict(turn=turn,wire_sha256=digest(data),region_cursor=ret['cursor'],
                            motion_cursor=ret['motion_context']['cursor'],pending_in_archive=missing))
    assert windows[0]['pending_in_archive']==[18] and not windows[1]['pending_in_archive']
    assert windows[0]['region_cursor']==18 and windows[0]['motion_cursor']==17
    h.acknowledge('unordered','r2',[caps[1]])
    assert caps[0] in h.missing('unordered')
    rejects(h.acknowledge,'unordered','r2',[caps[0]])
    assert crossings
    return dict(run=root.name, context_sha256=digest(c.read_bytes()), windows=windows,
                differing_contacts=crossings, interaction='synthetic original driver, side ACK counterfactual')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('checks require non-optimized Python')
    out = Path(os.environ['R04_OUTPUT'])
    for label, fn, root in zip(('Panda','OpenArm','Delta'),(panda,openarm,delta),sys.argv[1:],strict=True):
        result = fn(Path(root))
        (out/(label+'.json')).write_text(json.dumps(result,indent=2))
        print(label,result['run'],'ok',flush=True)
