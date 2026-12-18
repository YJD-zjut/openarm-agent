"""Rebuild a compact index directly from the independent EM evidence bundle."""
from pathlib import Path
import json
import sys
import hashlib
from rua_e.audit import result,read
from rua_e.motion import trajectory
from rua_e.tasks import task

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'research/r03_d_monitor/review'))
from live_views import audit

ids=dict(F01='112ce38c',F02='d584afb4',F03='fc1dddc9',F04='6f138f09',F05='a285b7d4',
         F06='8ce02592',F07='c08ea01f',A01='56929c21',A02='c3c575db',A03='fc6ff9ec',
         A04='d9cddaff',A05='26791123',A06='ec35f4b7',V02='3efda8be',N01='21bb3221')

def summarize(base):
    runs={}
    for tag,prefix in ids.items():
        root,=(base/'runs').glob(prefix+'*')
        if tag=='N01':
            runs[tag]=dict(run=root.name,comparison=read(root/'comparison.json'))
            continue
        cfg=read(root/'config.json')
        assert cfg==task(*cfg['case'].split('-'))[0]
        record=read(root/('fixed.json' if tag.startswith('F') else 'registration.json'))
        assert record['config_sha']==task(*cfg['case'].split('-'))[3]
        item=runs[tag]=result(root)
        item['config_sha']=record['config_sha']
        if tag.startswith('F'):
            assert record['stale_rejected']
            continue
        if tag=='V02':
            # Observation only, the layout suffix is not a lift task.
            item['goal']='observe'
            for key in ('T1','last'):
                item.pop(key)
        item['version']=record['code']
        item['trajectory']=trajectory(root)
        item['views']=[{k:v for k,v in row.items() if k!='red_top_estimate'} for row in audit(root)]
        item['responses']=[]
        for j in range(item['requests']):
            resp=read(root/f'{j}.response.json')
            row=dict(bridge_id=resp['bridge_request_id'],error=resp.get('error'),
                     seconds=resp.get('seconds'),tokens=resp.get('usage',{}).get('total_tokens'))
            item['responses'].append(row)
        assert item['tokens']==sum(x['tokens'] or 0 for x in item['responses'])
    for tag in ['X01','X02','X03']:
        p=base/('EM-'+tag)
        resp=read(p/'response.json')
        runs[tag]=dict(proposal_only=True,bridge_id=resp['bridge_request_id'],
                       seconds=resp['seconds'],tokens=resp['usage']['total_tokens'],
                       input_sha=hashlib.sha256((p/'wire.json').read_bytes()).hexdigest(),
                       calls=resp['choices'][0]['message'].get('tool_calls',[]))
    return runs

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2,ensure_ascii=False))
