"""Offline LT joins for real submitted and unsubmitted plans."""
import sys,json
from pathlib import Path
from r02_pack import restore
from tempfile import TemporaryDirectory
from r02e_audit import rows

def join(root):
    with TemporaryDirectory() as d:
        restore(root,Path(d))
        events=list(rows(next(root.glob('?'*32+'.jsonl'))))
        by_id={e['call_id']:e for e in events if e['kind']=='receipt'}
        issued=[]
        for f in sorted(root.glob('*.response'),key=lambda f:int(f.stem)):
            msg=json.loads(f.read_bytes())['choices'][0]['message']
            history=json.loads((Path(d)/f.with_suffix('.wire').name).read_bytes())['messages']
            for message in history:
                if message.get('role')=='tool':
                    for a in issued:
                        if a['call']==message['tool_call_id'] and a['seen'] is None:
                            a['seen']=f.stem
                            a['delivered']=json.loads(message['content']).get('reason')
            for a in msg.get('tool_calls',[]):
                r=by_id.get(a['id'],{}).get('result',{})
                issued.append(dict(turn=f.stem,call=a['id'],name=a['function']['name'],args=json.loads(a['function']['arguments']),seen=None,ref=r.get('ref'),status=r.get('status'),reason=r.get('reason'),execution=r.get('execution'),peak=r.get('prediction',{}).get('peak')))
        return issued
if __name__=='__main__':
    for k in sys.argv[1:]:
        p=Path('r03_data')/k
        raw=join(p)
        (p/'delivery.json').write_text(json.dumps(raw,indent=2))
        print(k,[(r['turn'],r['name'],r['seen'],r['status']) for r in raw if r['name'] in ('execute_plan','preview_move','prior_effect','recall')])
