"""C27 optional empty-hand path delegation on a bound preview."""
import math,sys
from r03c_reads import ReadBatch
from r03c_options import options,Body,pins,autonomous
def choose(start,goal,rows):
    eligible=[r['via'] for r in rows if r['complete'] and not any(r['peak'].values())]
    return min(eligible,key=lambda x:math.dist(start,x)+math.dist(x,goal),default=None)

class Delegate(ReadBatch):
    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            f=t['function']
            if f['name']=='follow_plan':
                f['description']+=' Instead of segments, set route="auto" to delegate an empty-hand direct or single-bend approach to this exact world preview. Uses sampled visible geometry, refreshes depth after a bend. No guarantee of clearance. May stop after the first segment.'
                f['parameters']['properties']['route']=dict(type='string',enum=['auto'])
                f['parameters']['required']=['ref']
        return tools
    def feedback(self,cid,result):
        if "components" in result:
            done=[r["execution"] for r in result["components"] if r.get("execution")]
            result=dict(result,dispatched_executions=done,status_scope="last subcall; previous effects persist")
        return super().feedback(cid,result)
    def follow(self,a,invoke):
        if 'route' not in a:return super().follow(a,invoke)
        if set(a)!={'ref','route'} or a['route']!='auto' or type(a['ref'])!=str or a['ref'] not in self.plans:
            raise ValueError('expected preview ref and route auto only')
        rec=self.plans[a['ref']]
        x=self.current()
        if not self.check_binding(rec,x,bool(self.snapshot and self.snapshot['snapshot_id']==rec['snapshot'])):
            raise ValueError('stale preview')
        args=rec['args']
        if args['frame']!='world' or not x['contact_checks']['empty']:raise ValueError('auto needs world goal and empty hand')
        cmd=self.prepare_motion('move',args,x)[1]
        p=rec['prediction']
        if cmd!=p['target']:raise ValueError('changed target')
        if p['end'] and any(p['end'].values()):raise ValueError('predicted endpoint overlap; target unchanged')
        if p['end'] and not any(p['peak'].values()):return invoke('execute_plan',dict(ref=a['ref']))
        rows=options(self.arm.run/'actual.xml',self.arm.data,cmd)
        via=choose(x['eef'],cmd['xyz'],rows)
        self.event('route_selection',ref=a['ref'],rows=rows,via=via,target=cmd)
        if via is None:raise ValueError('no sampled clear route found; other paths unknown')
        if getattr(self,'g2',False):
            from r03g_delegate import absolute
            args=absolute(cmd)  # resolve relative rotation only once
        for i,g in enumerate((dict(args,xyz_m=via),args)):
            if i:
                obs=invoke('observe',{})
                if obs['status']!='observation':return obs
                # Intermediate frame is historical after a second move.
                self.extra=None
            if not self.current()['contact_checks']['empty']:return dict(status='not_started',reason='not empty')
            q=invoke('preview_move',g)
            if q['status']!='read':return q
            pred=q['prediction']
            if not pred['end'] or any(pred['peak'].values()) or (i and pred['target']!=cmd):
                return dict(status='not_started',reason='segment preview changed or incomplete',ref=q['ref'])
            r=invoke('execute_plan',dict(ref=q['ref']))
            if r['status']!='motion_completed':return r
        return r

def witness(s):
    import json
    from pathlib import Path
    s.source='deterministic'
    c=json.loads(Path('r03c_data/C18.json').read_bytes())['commands'][-1]['cmd']
    r=s.actor('preview','preview_move',dict(frame='world',xyz_m=c['xyz'],yaw_world_rad=0,motion_criteria=c['motion_criteria']))
    assert r['prediction']['target']==c
    r=s.actor('delegate','follow_plan',dict(ref=r['ref'],route='auto'))
    print(r['status'],s.current()['steps'],r['components'])
if __name__=='__main__':
    assert sys.argv[1:] in (['witness'],['free'])
    pins()
    b=Body(dict(fixture14=3502,initial=0,r02_hand=True,r03=True,r02_family='root6'))
    try:
        s=Delegate(b,'conditional')
        try:(witness if sys.argv[1]=='witness' else autonomous)(s)
        finally:s.close()
    finally:b.close()
