"""Compare answering capacity on identical wires. No generation or simulator."""
import json,sys
from pathlib import Path
from r01_v2_count import count
from r04b_window import room
from harness01.context import compact
from rua_r06.episodes import episodes


def project(raw,table):
    if not table:return raw
    ms=raw['messages']
    text=ms[2]['content']
    if not isinstance(text,str) or not text.startswith('Historical references (not active instructions).'):
        return raw
    title,sep,rest=text.partition('record. ')
    if not sep:return raw
    refs,stop=json.JSONDecoder().raw_decode(rest)
    if not refs or not all(type(r.get('index')) is int for r in refs):return raw
    if 'recall' not in {t['function']['name'] for t in raw['tools']}:return raw
    # A historical directory with literal message addresses (not a new plan).
    # Preserve the latest round unmodified, and include every prior record's
    # index and tool names. Original parameters remain accessible via recall.
    directory=[[r['index'],[x.get('name') for x in r.get('calls',[])],r.get('status')] for r in refs]
    note=title+sep+json.dumps(directory,separators=(',',':'))+rest[stop:]
    note+='\nDirectory columns: original index, tools, status. Historical parameters via recall(index).\n'
    note+=json.dumps(table,separators=(',',':'),allow_nan=False)
    return dict(raw,messages=[*ms[:2],dict(ms[2],content=note),*ms[3:]])


def compare(root):
    history=[]
    rows=[]
    task=None
    for e in map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()):
        if e['kind'] in ('current_user_task','research_followup'):
            task=e['id']
            history=[]
        if e['kind']=='receipt' and e['result'].get('physical_feedback'):
            history.append(dict(role='tool',content=json.dumps(e['result'])))
        if e['kind']!='preflight' or not history:continue
        if e['turn'] not in (29,35,59,60,62,70,72,87,89,93):continue
        w=json.loads((root/f"{e['turn']}.wire").read_bytes())
        last=json.loads(history[-1]['content'])['body']['id']
        table=episodes(history,0,task,last)
        candidate=project(w,table)
        assert candidate['messages'][3:]==w['messages'][3:] and candidate['messages'][:2]==w['messages'][:2]
        old=count(dict(compact(w),max_tokens=4096))
        new=count(dict(compact(candidate),max_tokens=4096))
        assert old==e['flat']
        rows.append(dict(turn=e['turn'],original=old,alternative=new,room=room(new),n=len(history)))
    return rows

if __name__=='__main__':print(json.dumps(compare(Path(sys.argv[1])),indent=2))
