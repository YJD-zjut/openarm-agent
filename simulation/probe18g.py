"""Post-hoc deterministic diagnostic. No access to labels during control."""
from run18f import Review, Segment
from pre18g import read, Path, json, sys
import hashlib

def calls(p):
    return [json.loads(c['function']['arguments']) for m in read(p/'history.json') for c in m.get('tool_calls',[]) if c['function']['name']=='locate_object']

def main(old):
    key='J2'
    f=old/read(old/'Q18f'/key/'run.json')['run']
    g=Path('runs')/read(Path('runs/V18f')/key/'run.json')['run']
    task=Review('probeG2',key)
    cfg,*_=task.setup()
    s=Segment(cfg)
    task.sim=s
    ev={'requests':[], 'calls':[],'termination':'diagnostic'}
    def tool(n,**kw):
        r=task.call(s,n,kw,ev)
        ev['calls'].append(dict(tool=n,args=kw,result=r))
        return r
    def locate(a):
        return tool('locate_object',**dict(a,snapshot_id=s.snap))['id']
    def same(p,a):
        def h(p,i):
            return hashlib.sha256((p/(i+a['camera']+'.png')).read_bytes()).hexdigest()
        return h(s.run,s.snap)==h(p,a['snapshot_id'])
    try:
        tool('get_robot_snapshot')
        fa,ga=calls(f),calls(g)
        # G's last retry and F's actionable wrist box evaluated at one fresh snapshot.
        ev['rgb_equal']=[same(g,ga[-2]),same(f,fa[-2])]
        if not all(ev['rgb_equal']):
            ev['termination']='image_drift'
            return
        for a in [ga[-2],fa[-2]]:
            r=tool('prepare_grasp_preview',object_id=locate(a))
        if not r['options']:return
        for c in read(f/'events.json')['calls']:
            if c['tool']=='prepare_grasp_preview' and c['result'].get('options'):
                ev['same_plan']=all(c['result']['options'][0][k]==r['options'][0][k] for k in ('contact_m','width_m','yaw_rad'))
                break
        if not ev.get('same_plan'):return
        z=tool('execute_grasp_attempt',preview_id=r['options'][0]['preview_id'],after_operation=s.ops)
        if s.locked or z['status']!='motion_completed':return
        tool('get_robot_snapshot')
        ev['basket_rgb_equal']=same(f,fa[-1])
        if not ev['basket_rgb_equal']:return
        token=locate(fa[-1])
        tool('place_on_support',target_id=token,snapshot_id=s.snap,after_operation=s.ops)
    finally:
        (s.run/'diagnostic.json').write_text(json.dumps(ev))
        s.close()

if __name__=='__main__':main(Path(sys.argv[1]))
