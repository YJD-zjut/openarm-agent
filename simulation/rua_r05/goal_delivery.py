"""Goal projection and cost from actual root requests; never replay any operation."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from rua_r05.signal_history import check,one


def audit(root,first_only=False):
    root=Path(root)
    ledger=one(root.glob('?'*32+'.jsonl'))
    tasks=[]
    digest=sha256()
    cost=0
    turn=0
    with ledger.open('rb') as f:
        for line in f:
            digest.update(line)
            e=json.loads(line)
            if e['kind']=='research_followup':
                check(e['after_turn']==turn and tasks[-1].get('answer_turn')==turn,'boundary')
                if first_only:break
            if e['kind'] in ('research_followup','current_user_task'):
                tasks.append(dict(id=e['id'],text=e['task'],turns=[],tools=Counter(),root_tokens=0))
            elif e['kind']=='preflight':
                turn+=1
                task=tasks[-1]
                raw=(root/f'{turn}.wire').read_bytes()
                check(turn==e['turn'] and sha256(raw).hexdigest()==e['wire'],'input')
                w=json.loads(raw)
                ms=w['messages']
                h='Active goal (same ID denotes continuation): '
                value=ms[1]['content'].split('\n',1)[0]
                check(ms[1]['role']=='user' and value.startswith(h) and
                    json.loads(value[len(h):])==dict(event_id=task['id'],task=task['text']),'header')
                response=(root/f'{turn}.response').read_bytes()
                u=json.loads(response)
                ch=one(u['choices'])
                calls=ch['message'].get('tool_calls') or []
                usage=u['usage']
                check(usage['prompt_tokens']==e['expected'] and usage['total_tokens']==
                      e['expected']+usage['completion_tokens'],'usage')
                cost+=usage['total_tokens']
                task['root_tokens']+=usage['total_tokens']
                task['tools'].update(c['function']['name'] for c in calls)
                task['turns'].append(dict(turn=turn,wire=e['wire'],response=sha256(response).hexdigest(),
                    last_role=ms[-1]['role'],tokens=usage['total_tokens'],completion=usage['completion_tokens'],
                    finish=ch['finish_reason']))
            elif e['kind']=='charge':
                check(e['turn']==turn and e['spent']==cost,'root charge')
            elif e['kind']=='answer':
                check(turn==e['turn'] and e['text']==ch['message']['content'] and not calls,'answer')
                tasks[-1].update(answer_turn=turn,textual_tool_marker='<tool_call>' in (e['text'] or ''))
    check(e['kind']==('research_followup' if first_only else 'end'),'unclosed')
    return dict(run=root.name,ledger_through=e['id'],digest=digest.hexdigest(),tasks=tasks,
                root_tokens=cost,scope='Projection and root usage only, no proof of goal understanding.')
if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[1],sys.argv[2:]==['first']),indent=2,allow_nan=False))
