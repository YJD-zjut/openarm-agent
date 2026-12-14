from trial17c import *
class Late(ViaTask):
    def setup(self):
        cfg,api,t,b=super().setup()
        self.props=next(x['function']['parameters']['properties'] for x in api if x['function']['name']=='place_on_support')
        self.field=self.props.pop('via_world_m')
        return cfg,api,t,b
    def call(self,s,n,a,e):
        r=super().call(s,n,a,e)
        if n=='execute_grasp_attempt' and r.get('status')=='motion_completed' and s.carry is not None:
            self.props['via_world_m']=self.field
        return r
if __name__=='__main__':
    root=Path('runs/late17c')
    root.mkdir()
    (root/'version.json').write_text(json.dumps(dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),order=[31,23])))
    for i in [31,23]:
        key='D'+str(i)
        text=TASKS['D'].split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.'
        run(key,experiment=Late(root,key,dict(initial=i,suite12='D'),text,None))
