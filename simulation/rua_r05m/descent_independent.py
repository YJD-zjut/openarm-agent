"""Independent single-state D086-091 raw request contrast; no model/physics."""
import copy,hashlib,json,os
from pathlib import Path

def main(root,parent):
    root=Path(root);base=json.loads(Path(parent).read_text());results=[];wires={};total=0;completion=0
    for i in range(86,92):
        tag=f'R05D{i:03}';raw=(root/'raw'/f'{tag}.wire').read_bytes();w=json.loads(raw);rraw=(root/f'{tag}.response').read_bytes();r=json.loads(rraw);meta=json.loads((root/f'{tag}.json').read_text())
        assert hashlib.sha256(raw).hexdigest()==meta['sha'];assert hashlib.sha256(rraw).hexdigest()==meta['response_sha']
        assert r['usage']['total_tokens']==meta['total']
        assert r['choices'][0]['finish_reason']=='tool_calls'
        call=r['choices'][0]['message']['tool_calls'];assert len(call)==1 and call[0]['function']['name']=='preview_move'
        args=json.loads(call[0]['function']['arguments']);assert args['frame']=='world' and args['xyz_m'][:2]==[.061,.121] and args['yaw_world_rad']==0
        assert args['xyz_m'][2]==(.105 if i in [88,89] else .075)
        # All common factors preserved except registered final diagnostic and context-derived answer room.
        a=copy.deepcopy(w);b=copy.deepcopy(base);a.pop('max_tokens');b.pop('max_tokens')
        a['messages'][-1]['content']=b['messages'][-1]['content'];assert a==b
        last=json.loads(w['messages'][-1]['content']);original=json.loads(base['messages'][-1]['content'])
        assert {k:last[k] for k in original}==original
        assert set(last)-set(original)==(set() if i in [86,91] else {'diagnostic'})
        assert w['max_tokens']+r['usage']['prompt_tokens']==32760
        total+=r['usage']['total_tokens'];completion+=r['usage']['completion_tokens'];wires[i]=w
        results.append(dict(tag=tag,mode=meta['mode'],z_m=args['xyz_m'][2],prompt_tokens=r['usage']['prompt_tokens'],completion_tokens=r['usage']['completion_tokens'],max_tokens=w['max_tokens'],finish_reason=r['choices'][0]['finish_reason']))
    assert total==106752 and completion==450
    assert wires[86]==wires[91]==base and wires[87]==wires[90] and wires[88]==wires[89]
    out=dict(contributor='Monitor',archive_sha256=hashlib.sha256((root/'wires.tar.xz').read_bytes()).hexdigest(),groups=results,total_tokens=total,completion_tokens=completion,original_pair_matches_parent_request=True,only_request_differences=['last tool content diagnostic','max_tokens computed as 32760 minus prompt_tokens'],model_calls=0,physical_integrations=0,scope='Six existing single-state requests and outputs. Queries only, not executed motion, stable causal mechanism, generalization or model success.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])
