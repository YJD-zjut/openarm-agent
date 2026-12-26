"""B04 offline only. Project public S023 receipts at actual preflight boundaries."""
from pathlib import Path
from hashlib import sha256
import json
import sys
from rua_r06.archive_context import retain
from rua_r06.reconcile import check, lines


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, allow_nan=False).encode()).hexdigest()


class Window:
    """Immutable prefix, with an independently acknowledged delivery cursor."""
    def __init__(self):
        self.log = []
        self.ids = {}
        self.ack = 0

    def add(self, event):
        key = event['id']
        if key in self.ids:
            check(self.ids[key] == digest(event), 'conflicting event')
            return
        self.ids[key] = digest(event)
        self.log.append(event)

    def snapshot(self, base=None):
        n, previous, data = base or (0, digest([]), {})
        check(0 <= n <= len(self.log) and digest(self.log[:n]) == previous, 'wrong history')
        state = dict(data)
        for e in self.log[n:]:
            source = e['id']
            k = e['kind']
            if k=='sample' and 'task' not in state:
                state['initial_state']=e['state']['id']
            elif k in ('current_user_task','research_followup'):
                state['task'] = dict(source=source, instruction=e['task'], start_state=e.get('state_id',state.pop('initial_state',None)))
                state.pop('frame', None)
            elif k == 'observation':
                if e['steps'] >= state.get('frame',{}).get('step',-1):
                    state['frame'] = dict(source=source, step=e['steps'], sensors=e['cameras'])
            elif k == 'receipt':
                r = e['result']
                body = r.get('body')
                if not r.get('execution') or not body or body.get('status') != 'confirmed':
                    continue
                old = state.get('last_confirmed', {})
                f = r['physical_feedback']
                if body['steps'] <= old.get('step',-1):
                    continue
                delta = None
                if old.get('step') == f['start_step'] and 'eef_m' in old:
                    delta = [round(a-b,7) for a,b in zip(body['eef'], old['eef_m'])]
                state['last_confirmed'] = dict(source=source,execution=r['execution'],
                    action=f['request']['name'], status=r['status'], step=body['steps'],
                    sim_s=body['time'], eef_m=body['eef'], gap_m=body['gap_m'],
                    contact=body['contact_checks'], tcp_delta_m=delta)
            elif k == 'isolated':
                r = e['receipt']
                check(r['status']=='unknown' and r['unverified_backend_report']['execution_permission'] is False,'isolation')
                state['unresolved'] = dict(source=source, execution=r['execution'],
                    request=r['physical_feedback']['request'], status='unknown', current_body='unknown',
                    verified_delta=None, execution_permission=False,
                    unverified_first=r['unverified_backend_report']['evidence']['reported_first'])
        return len(self.log), digest(self.log), state

    def delta(self):
        return self.ack, len(self.log), self.log[self.ack:]

    def sent(self, packet, success):
        start, end, rows = packet
        check(start == self.ack and start <= end <= len(self.log)
              and rows == self.log[start:end], 'stale delivery')
        if success:
            self.ack = end


def project(wire, state):
    head,*tail = wire['messages']
    check(head['role']=='system','header')
    note = ('\nRecorded working state at request time. Prior observations are historical. '
            'TCP displacement is not object displacement. Unresolved execution invalidates '
            'the prior body as current. '+json.dumps(state, separators=(',',':'),allow_nan=False))
    return dict(wire,messages=[dict(head, content=head['content']+note),*tail])


def run(root, out):
    from r01_v2_count import count
    from r04b_window import room
    check(root.name=='8de830802ad044c99499c73d6fe66ac4','S023')
    out.mkdir()
    window = Window()
    diag = None
    prior = None
    records = []
    for e in lines(next(root.glob('?'*32+'.jsonl'))):
        if e['kind']=='sample' and any(x['kind']=='current_user_task' for x in window.log):
            continue
        if e['kind'] in ('current_user_task','research_followup','observation','isolated','receipt','sample'):
            if e['kind']=='isolated':
                diag = e
            window.add(e)
        if e['kind']!='preflight' or e['turn']<21:
            continue
        n=e['turn']
        pending=window.snapshot(prior)
        check(pending==window.snapshot(),'late summary')
        prior=pending
        state=pending[2]
        raw=(root/f'{n}.wire').read_bytes()
        check(sha256(raw).hexdigest()==e['wire'],'source')
        a=json.loads(raw)
        b=retain(a,diag)
        c=project(b,state)
        row=dict(turn=n, original=e['wire'], through=pending[0], state=state,
                 added=len(window.delta()[2]), budget=a['max_tokens'])
        if n in (51,55,65):
            pair=[x["result"] for x in window.log if x["kind"]=="receipt" and x["result"].get("execution") and x["result"].get("body")][-2:]
            row["existing_operands"]=len(pair)==2 and all(r["execution"] in str(b["messages"]) and all(str(v) in str(b["messages"]) for v in r["body"]["eef"]) for r in pair)
        if n in (22,23,28,29,48,49,51,55,65,66):
            for key, w in zip('ABC',(a,b,c)):
                check(w['messages'][1:]==a['messages'][1:] and w['tools']==a['tools'],'loss')
                size=count(dict(w,max_tokens=4096))
                new=dict(w,max_tokens=room(size))
                if key=='A':
                    check(new==a,'count')
                if key=='B' and n in (51,55,65):
                    check(new==json.loads((root.parent/'R06D014'/f'{n}.wire').read_bytes()), 'D014 drift')
                data=json.dumps(new).encode()
                row[key]=dict(prompt=size,output=room(size),fits=room(size)>=4096,
                              cause=b'release support lost' in data,sha=sha256(data).hexdigest())
                if key=='C' and n in (51,55,65):
                    (out/f'{n}.wire').write_bytes(data)
            print(n,*[row[key]['prompt'] for key in 'ABC'],flush=True)
        records.append(row)
        window.sent(window.delta(), True)  # replay assumption, not evidence of model use
    (out/'comparison.json').write_text(json.dumps(records,indent=2))


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
