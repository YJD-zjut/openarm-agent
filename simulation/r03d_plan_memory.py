"""Keep sampled geometric estimates linked to their original capture. No motion authority."""
import json

def annotate(note,records,snapshot):
    prefix,sep,data=note.partition('record. ')
    if not sep or not prefix.startswith('Historical references '):return note
    refs,end=json.JSONDecoder().raw_decode(data)
    seen=set()
    for row in refs:
        key=row.get('ref')
        if not key or key in seen or key not in records:continue
        r=records[key]
        if r.get('ref')!=key or not r.get('state') or not r.get('snapshot'):continue
        pred=r['prediction']
        same=bool(snapshot and snapshot.get('snapshot_id')==r['snapshot'] and snapshot.get('state_id')==r['state'])
        row['sampled_preview_only']=dict(state=r['state'],snapshot=r['snapshot'],same_capture=same,
            goal=r['args'],peak=pred['peak'],end=pred['end'],limits=pred['limits'])
        seen.add(key)
    return prefix+sep+json.dumps(refs)+data[end:]
