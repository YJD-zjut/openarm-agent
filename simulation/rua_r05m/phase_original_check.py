"""Independent first-answer physical windows from original execution identity."""
import hashlib,json,os
from pathlib import Path

def main(root):
    root=Path(root);manifest=json.loads((root/'manifest.json').read_text());results=[]
    for tag in ['R05S011','R05S012','R05S013','R05S014']:
        uid=next(x.split('/')[0] for x in manifest[tag]['files'] if x.endswith('actual.xml'));p=root/'raw'/uid
        ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()]
        measure=[json.loads(x) for x in (p/'evaluation/a11.jsonl').read_text().splitlines()]
        answer=next(r for r in ledger if r['kind']=='answer')
        receipts=[r for r in ledger if r['kind']=='receipt' and int(r['id'].split('/')[-1])<int(answer['id'].split('/')[-1]) and r.get('result',{}).get('execution')]
        executed={r['result']['execution'] for r in receipts}
        first=[r for r in measure if r['key'][0]=='init' or r['key'][0] in executed];assert first
        settled=next(r for r in first if r['key'][0]=='init' and r['terminal'])
        objects={}
        for body,initial in settled['objects'].items():
            usable=[r for r in first if body in r['objects']];obj=[r['objects'][body] for r in usable]
            held=[r for r in usable if {f[0] for f in r['fingers'] if f[1]==int(body) and f[2]} >= {15,17} and not r['objects'][body]['links']]
            tail=[]
            for r in reversed(usable):
                ob=r['objects'][body]
                if not ob['links'] or any(f[1]==int(body) for f in r['fingers']):break
                tail.append(r)
            objects[body]=dict(initial_xyz=initial['xyz'],max_center_rise_m=max(v['xyz'][2]-initial['xyz'][2] for v in obj),final_delta_m=[obj[-1]['xyz'][i]-initial['xyz'][i] for i in range(3)],bilateral_no_support_samples=len(held),support_without_finger_tail_s=tail[0]['time']-tail[-1]['time'] if len(tail)>1 else 0.,scope='Per body ID from physical evidence, not inferred semantic target identity or whole success score.')
        bound=sorted({tuple(r['key']) for r in first if r['key'][0]!='init'})
        assert all(k[0] in executed for k in bound)
        # Sampled wire files are incomplete; report exactly supplied subset, no whole-cost claim.
        wire=[]
        for f in sorted(p.glob('*.wire'),key=lambda q:int(q.stem)):
            response=f.with_suffix('.response');assert response.is_file()
            r=json.loads(response.read_text());wire.append(dict(turn=int(f.stem),request_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),response_sha256=hashlib.sha256(response.read_bytes()).hexdigest(),usage=r['usage']))
        end=next(r for r in reversed(ledger) if r['kind']=='end')
        results.append(dict(tag=tag,run=uid,first_answer_turn=answer['turn'],first_answer_ledger_id=answer['id'],included_execution_keys=bound,first_window_last_physical_s=first[-1]['time'],whole_episode_last_physical_s=measure[-1]['time'],objects=objects,supplied_model_turns=wire,end=end))
    out=dict(contributor='Monitor',peer_fixed='001b4a1a',results=results,model_calls=0,physical_integrations=0,scope='Original first-answer window includes only exact execution keys received before that answer, avoiding final-state/nearest-time relabeling. Per-body effects are not semantic task scoring, independent geometry recreation, withdrawal proof or all-turn model cost.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('four original first-answer physical windows reconciled')

if __name__=='__main__':
    import sys
    main(sys.argv[1])
