"""OF312 control. Only exact archived responses to two read queries. No dispatcher."""
from copy import deepcopy
from hashlib import sha256
import json
from time import monotonic
from .area_probe import fact
from .cell import Cell
from .cell_view import exact
from .gap_audit import records
from .inspection import order


def read_only():
    h,d,get=records('312')
    transcript=json.loads(get('events.json'))['calls']
    controls=[]
    by_id={}
    for i in (6,7,9):
        parent,=[x for x in transcript if x['i']==i]
        entries=parent['result']['components']
        if i==6:
            assert 'unsupported function: enumerate' in parent['result']['output']['error']
            cid=parent['id']
        for c in entries:by_id[c['id']]=c
        if i==6:continue
        old=entries[-1]['result']
        before=deepcopy(old)
        new=order(old)
        assert old==before and not new['executed']
        assert sorted(old['options'],key=lambda x:x['preview_id'])==sorted(
            new['options'],key=lambda x:x['preview_id'])
        first=new['options'][0]
        assert first['inspection_for']==old['options'][0]['preview_id']
        controls.append(dict(source_turn=i,original_px=old['options'][0]['projected_border_px'],
                             paired_px=first['projected_border_px'],
                             before=[r['preview_id'] for r in old['options']],
                             after=[r['preview_id'] for r in new['options']]))
    rt=list(map(json.loads,get('runtime.jsonl').splitlines()))
    reads=[v for v in rt if v['event']=='program_component' and v['turn'] in (6,7)]
    assert [v['tool'] for v in reads]==['get_robot_snapshot','prepare_grasp_preview']
    argv,=fact('312','6.raw')['choices'][0]['message']['tool_calls']
    assert argv['id']==cid and argv['function']['name']=='workspace'
    args=json.loads(argv['function']['arguments'])
    chunks=[]
    for raw in get('6.sse').splitlines():
        if not raw.startswith(b'data:') or raw.endswith(b'[DONE]'):continue
        frame=json.loads(raw[5:])
        for item in frame['choices'][0]['delta'].get('tool_calls',[]):
            chunks.append(item['function'].get('arguments',''))
    assert ''.join(chunks)==argv['function']['arguments']
    tests=[]
    for enabled,early in [(False,True),(True,True),(True,False)]:
        marks=[]
        def read(name,kw):
            r=reads[len(marks)]
            assert r['tool']==name and exact(r['args'],kw)
            marks.append(dict(source_turn=r['turn'],name=name,key=r['cid'],query=kw))
            return dict(status='read',value=by_id[r['cid']]['result'])
        cell=Cell(cid,{},monotonic()+10,lambda *a,**kw:None,echo_value=True,
                  data_inspection=enabled,output_alias=True)
        try:
            for fragment in chunks:
                cell.feed(fragment)
                if early and not marks and cell.pending and 'call' in cell.pending:
                    cell.resume(read,unwrap=True)
            result=cell.finish(cid,args,read,unwrap=True)
        finally:
            cell.cancel()
        test=dict(enabled=enabled,resolve_first_read_before_seal=early,reads=marks)
        if enabled:
            v=result['result']
            assert len(marks)==2 and v['yidx']==reads[1]['args']['index']
            assert v['sid']==reads[1]['args']['snapshot_id']
            assert exact(v['preview'],by_id[reads[-1]['cid']]['result'])
            test.update(index=v['yidx'],snapshot=v['sid'])
        else:
            assert len(marks)==1 and 'unsupported function: enumerate' in result['error']
            test.update(error=result['error'])
        tests.append(test)
    return dict(source=d.name,turn=6,code_sha=sha256(args['code'].encode()).hexdigest(),
                fragments=len(chunks),cases=tests,permutations=controls,
                scope='Two logged read calls in a sandbox. Neither motion nor a new model decision.')


if __name__=='__main__':
    assert __debug__
    print(json.dumps(read_only(),indent=1,allow_nan=False))
