"""One developer motion, followed only by explicit separate decisions."""
from r03d_return import Body,Workspace,pins,probe
from r03d_support import validate
from r03c import tool

class Landing(Workspace):
    @property
    def model_tools(self):
        return super().model_tools+[tool('lower_until_support',
            'Descend with a held load toward a world TCP point. Stop at the first control boundary with table contact or at the pose tolerance. No automatic release. Check actual support and pose.',
            dict(xyz_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3),
                 yaw_world_rad=dict(type='number')),['xyz_m','yaw_world_rad'])]
    def prepare_motion(self,name,args,state):
        if name!='lower_until_support':return super().prepare_motion(name,args,state)
        if set(args)!={'xyz_m','yaw_world_rad'}:raise ValueError('world pose required')
        target,cmd,n=super().prepare_motion('move',dict(frame='world',**args),state)
        cmd['until_support']=True
        validate(cmd,state,state['contact_checks'],1)
        return dict(target,until_support=True),cmd,n

if __name__=='__main__':
    import sys
    mode={'original':'table','anchor':'table_anchor'}[sys.argv[1] if len(sys.argv)>1 else 'original']
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support=mode))
    try:
        s=Landing(b,'conditional')
        try:probe(s,landing=True)
        finally:s.close()
    finally:b.close()
