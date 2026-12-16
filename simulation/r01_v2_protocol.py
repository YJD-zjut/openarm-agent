"""Offline action graph for review. Driver supplies observations and protected dispatch."""
import json
from r01_v2_plan import ROOT

VIEWS=json.loads((ROOT.parent/'a0/views.json').read_text())
EDGES={'start':('A','B'),'A':('B',),'B':()}


def dispatch(session,group,pose,cid,name,args):
    if not cid or cid in session.seen or not isinstance(cid,str):
        raise ValueError('identity')
    if name in ('observe','read_body_state') and args=={}:
        return pose,session.call(cid,name,args,session.current()['id'])
    if group!='choice' or name!='move_view' or args not in [{'view':v} for v in EDGES[pose]]:
        raise ValueError('unwitnessed edge')
    goal=args['view']
    result=session.call(cid,'move',VIEWS[goal],session.current()['id'])
    if result['status']!='motion_completed':
        raise RuntimeError(result['status'])
    return goal,result


if __name__=='__main__':
    class Mock:
        seen=set()
        def current(self):
            return dict(id='offline')
        def call(self,cid,name,args,state):
            self.seen.add(cid)
            return dict(status='motion_completed' if name=='move' else 'read')
    s=Mock()
    for pose,goal in [('start','A'),('start','B'),('A','B')]:
        assert dispatch(s,'choice',pose,pose+goal,'move_view',dict(view=goal))[0]==goal
    for group,pose,goal in [('review','start','B'),('choice','A','A'),('choice','B','A')]:
        try:
            dispatch(s,group,pose,'bad','move_view',dict(view=goal))
        except ValueError:
            continue
        raise AssertionError
    print('scripted graph only, no motion')
