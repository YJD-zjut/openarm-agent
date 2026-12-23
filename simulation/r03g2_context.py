"""Bound only the archive index, not the archive itself."""
import json

def directory(w,history):
    m=w['messages']
    if len(m)<3 or not isinstance(m[2].get('content'),str):return
    text=m[2]['content']
    if not text.startswith('Historical references '):return
    _,sep,s=text.partition('record. ')
    if not sep:return
    refs,_=json.JSONDecoder().raw_decode(s)
    if not refs:return
    last=max(i for i,msg in enumerate(history) if msg['role']=='assistant')
    # Preserve all original indices for past_view and detail. Omit obsolete
    # action dictionaries first, including old code and verbose receipts.
    header=('Historical directory only. Earlier assistant/tool records are retrievable '
            f'via recall(index), original message indices 2 through {last-1}. '
            'Not a current observation. Last historical entry: ')
    if 'recall' not in {t['function']['name'] for t in w.get('tools', [])}:
        # Index provenance does not imply that every record is retrievable.
        span=f'Original message indices 2 through {last-1}. ' if last>2 else ''
        header=f"Historical directory only. {span}Not a current observation. Last historical entry: "
    return dict(w,messages=[*m[:2],dict(role='user',content=header+str(refs[-1]['index'])),*m[3:]])
