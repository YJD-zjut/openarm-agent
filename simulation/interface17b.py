"""Descriptive audit, new identifiers alone are not fresh physical evidence."""
from stats17b import *
import hashlib
def main(group):
    data={}
    for row in lines(R/(group+'.audit.jsonl')):
        f=R/row['run']
        calls=read(f/'events.json')['calls']
        api={t['function']['name']:sorted(t['function']['parameters']['properties']) for t in read(f/'0.request.json')['tools']}
        snapshots=[]
        previews=[]
        position=None
        for c in calls:
            r=c['result']
            if c['tool']=='get_robot_snapshot' and 'snapshot_id' in r:
                sid=r['snapshot_id']
                position=r['steps']
                hashes=[hashlib.sha256((f/(sid+cam+'.png')).read_bytes()).hexdigest() for cam in ('agentview','robot0_eye_in_hand')]
                snapshots.append((position,*hashes))
            if c['tool']=='prepare_grasp_preview':
                previews.append(dict(i=c['i'],step=position,n=len(r.get('options',[])),reason=r.get('rejection',r.get('error'))))
        data[row['key']]=dict(api=api,snapshots=snapshots,identical=len(snapshots)-len(set(snapshots)),previews=previews)
        print(row['key'],len(snapshots),data[row['key']]['identical'],[z['n'] for z in previews])
    (R/(group+'.interface.json')).write_text(json.dumps(data,indent=2))
if __name__=='__main__':
    for g in sys.argv[1:]:main(g)
