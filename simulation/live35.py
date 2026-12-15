"""Local only. Per-episode visible aliases, physical keys stay inside their session."""
from liveha import task,run,sys
import cases35
from harness01.context import invoke
from harness01.live import attach
from harness01.preview35 import render,binding
from agent import local,spec,put
from PIL import Image
import json,base64,copy,hashlib

class Cards:
    def __init__(self,t,mode):
        self.t=t;self.mode=mode;self.ids={};self.cards={};self.views={};self.pending=None;self.i=0
        self.original=t.call
        t.call=self.call
        t.system+=' 若有附图，均来自已有观测。青色轮廓是候选，第二张如有轮廓为局部。橙色是附图所指候选的张开指垫及闭合趋势，粉色为接近方向及计划中心。均不保证物体身份或实际接触。'
        if mode=='CQ':
            setup=t.setup
            def extra():
                cfg,api,text,budget=setup()
                api.append(spec('inspect_candidate','按已有preview_id读取历史候选的全图、局部和指垫投影。只读，不恢复执行权。',dict(preview_id=dict(type='string')),['preview_id']))
                return cfg,api,text,budget
            t.setup=extra

    def alias(self,obj,reverse=False):
        if isinstance(obj,list):return [self.alias(z,reverse) for z in obj]
        if not isinstance(obj,dict):return obj
        out={}
        for k,v in obj.items():
            if k in ('snapshot_id','preview_id','id','target_id','object_id') and isinstance(v,str):
                if reverse=='history':out[k]=self.ids.get(v,'unknown-reference')
                elif reverse:
                    out[k]={a:b for b,a in self.ids.items()}.get(v,'unknown-reference')
                else:
                    out[k]=self.ids.setdefault(v,'r'+str(len(self.ids)+1))
            else:out[k]=self.alias(v,reverse)
        return out

    def call(self,s,n,a,e):
        if n=='inspect_candidate':
            k=a['preview_id']
            if k not in self.views:raise ValueError('no historical preview')
            self.pending=k
            return dict(preview_id=k,historical_only=True,expires_on_motion=True)
        if n=='execute_grasp_attempt':
            k=a['preview_id']
            if k not in self.views or k not in s.plans or not s.snap:raise ValueError('expired preview')
            cam,stamp,_,_=self.views[k]
            if stamp!=binding(s,cam,k):raise ValueError('changed pose or calibration')
            s.scene.ledger.emit('commit_check',preview=k,stamp=stamp,shown=k in self.cards,
                                motion_overlay=self.cards.get(k) in ('CP','CG'))
        z=self.original(s,n,a,e)
        if n in ('locate_object','prepare_grasp_preview'):
            oid=z.get('id') or a.get('object_id')
            opts=z.get('preview',z).get('options',[])
            if opts:
                cam=json.loads((s.run/(oid+'.json')).read_text())['source']['camera']
                for j,o in enumerate(opts):
                    key=o['preview_id']
                    mode=self.mode if self.mode!='CQ' else 'CP'
                    paths=[]
                    stamp=binding(s,cam,key)
                    if self.mode=='CQ' or (not self.cards and not self.pending and not j):
                        images,meta=render(s,cam,oid,key,mode)
                        for h,img in enumerate(images):
                            p=s.run/f'{key}.{h}.card.png'
                            Image.fromarray(img).save(p);paths.append(p)
                        s.scene.ledger.emit('card',snapshot=s.snap,cam=cam,object_id=oid,preview=key,
                                            stamp=stamp,meta=meta)
                        if self.mode not in ('CQ','CA'):self.pending=key
                    self.views[key]=(cam,stamp,mode,paths)
        return z

    def model(self,d):
        p=self.t.sim.run
        if self.pending:
            key=self.pending
            _,stamp,mode,paths=self.views[key]
            self._index(d,key)
            content=[dict(type='text',text='已有观测，关联预览 '+self.ids[key])]
            for path in paths:
                data=base64.b64encode(path.read_bytes()).decode()
                content.append(dict(type='image_url',image_url={'url':'data:image/png;base64,'+data}))
            d['messages'].append(dict(role='user',content=content))
            self.cards[key]=mode
            self.t.sim.scene.ledger.emit('presented',turn=self.i,preview=key,stamp=stamp,mode=mode)
            self.pending=None
        wire=copy.deepcopy(d)
        for m in wire['messages']:
            if m['role']=='tool':m['content']=json.dumps(self.alias(json.loads(m['content'])),ensure_ascii=False)
            for c in m.get('tool_calls',[]):
                f=c['function']
                try:f['arguments']=json.dumps(self.alias(json.loads(f['arguments']),'history'),ensure_ascii=False)
                except ValueError:pass
        put(p/f'{self.i}.visible.json',wire)
        put(p/f'{self.i}.refs.json',self.ids)
        result=invoke(wire,p,local)
        put(p/f'{self.i}.native.json',result)
        self.i+=1
        if result.get('choices'):
            for c in result['choices'][0]['message'].get('tool_calls',[]):
                f=c['function']
                try:f['arguments']=json.dumps(self.alias(json.loads(f['arguments']),True),ensure_ascii=False)
                except ValueError:pass
        return result

    def _index(self,d,key):
        for m in d['messages']:
            if m['role']=='tool':self.alias(json.loads(m['content']))
        return int(self.ids[key][1:])

if __name__=='__main__':
    mode,k=sys.argv[1:]
    assert mode in ('CA','CC','CP','CR','CG','CQ')
    t=task(mode,k);cards=Cards(t,mode);attach(t)
    run(k,experiment=t,model=cards.model)
