"""Independent fixed original memory counterfactual request audit; no model/physics."""
import copy,hashlib,json,os
from pathlib import Path

def main(root):
    root=Path(root);p=root/'raw/D080-085';parents={67:root/'raw/f71b6327e4df4ba19c8653d5d2f7cc12/67.wire',23:root/'raw/337b2a0503a149d8bbcad4a4103a078a/23.wire'}
    groups=[];total=0;generated=0;seconds=0.;wires={}
    for i in range(80,86):
        tag=f'R05D{i:03}';raw=(p/f'{tag}.wire').read_bytes();rraw=(p/f'{tag}.response').read_bytes();w=json.loads(raw);r=json.loads(rraw);m=json.loads((p/f'{tag}.json').read_text());parent=json.loads(parents[m['turn']].read_text())
        assert hashlib.sha256(raw).hexdigest()==m['sha'] and hashlib.sha256(rraw).hexdigest()==m['response_sha']
        a=copy.deepcopy(w);b=copy.deepcopy(parent);a.pop('max_tokens');b.pop('max_tokens');a['messages'][-1]=b['messages'][-1];assert a==b
        closure=next(c for msg in reversed(w['messages'][:-1]) for c in msg.get('tool_calls',[]) if c['id']==w['messages'][-1]['tool_call_id']);assert closure['function']['name']=='closure_history'
        data=json.loads(w['messages'][-1]['content']);assert data['status']=='read' and data['historical']
        assert len(data['records'])==(0 if m['mode']=='e' else 2)
        if m['mode']!='e':assert data['records'][0]['status']=='motion_completed' and data['records'][1]['status']=='interrupted'
        assert w['temperature']==0 and w['reasoning_effort']=='low'
        assert w['max_tokens']+r['usage']['prompt_tokens']==32760
        assert r['choices'][0]['finish_reason']!='length'
        total+=r['usage']['total_tokens'];generated+=r['usage']['completion_tokens'];seconds+=m['seconds'];wires[i]=w
        msg=r['choices'][0]['message'];calls=msg.get('tool_calls',[])
        if i<83:assert calls and not set(c['function']['name'] for c in calls)-{'surface_point','hand_relation'}
        else:assert not calls and r['choices'][0]['finish_reason']=='stop'
        groups.append(dict(tag=tag,parent_turn=m['turn'],mode=m['mode'],tokens=r['usage']['total_tokens'],completion=r['usage']['completion_tokens'],tools=[c['function']['name'] for c in calls],finish=r['choices'][0]['finish_reason']))
    assert total==95687 and generated==25926
    assert (p/'R05D082.wire').read_bytes()==parents[67].read_bytes()
    assert (p/'R05D083.wire').read_bytes()==parents[23].read_bytes()
    parent_response=json.loads(parents[67].with_suffix('.response').read_text());old=parent_response['choices'][0]['message']['tool_calls'];assert any(c['function']['name']=='move' for c in old)
    out=dict(contributor='Monitor',fixed_peer='001b4a1a',groups=groups,total_tokens=total,generated_tokens=generated,recorded_http_s=seconds,original_parent_wire_exact_tags=[82,83],same_input_parent67_original_move_vs_new_queries=True,model_calls=0,physical_integrations=0,scope='Only supplied raw requests/responses, actual history invocation and controlled field changes. Single-state two-parent diagnostic; physical S004 success, hidden cache cause and learning benefit not certified here.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(sys.argv[1])
