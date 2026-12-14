"""Force prefix to placement, then local actor chooses its own tools under old budget."""
from natural18j import Higher,Test,run
from geometry18k import measure
from recover18h import R,read,uid,put,Image,np,json,local
from track18j import frames

def launch(k,g):
    p=R/read(R/(g+'18f')/k/'run.json')['run']
    old=read(p/'events.json')['calls']
    class Live(Higher if g=='JC' else Test):
        def call(self,s,n,a,e):
            i=len(e['requests'])-1
            if i>4:return super().call(s,n,a,e)
            assert old[i]['tool']==n
            if n=='locate_object':
                oid=old[i]['result']['id'];row=read(p/(oid+'.json'));src=row['source']
                rev=s.snap+a['camera']
                assert (p/(src['revision']+'.png')).read_bytes()==(s.run/(rev+'.png')).read_bytes()
                token=uid();src.update(snapshot_id=s.snap,revision=rev);row['id']=token
                (s.run/(token+'.png')).write_bytes((p/(oid+'.png')).read_bytes())
                put(s.run/(token+'.json'),row)
                s.scene.cache[rev,a['query'],tuple(a['box'])]=row,np.asarray(Image.open(s.run/(token+'.png')))>0
            z=super().call(s,n,a,e)
            if i==4:
                snapshot=old[i]['result']['fresh_snapshot']['snapshot_id']
                for cam in self.cameras:
                    assert (p/(snapshot+cam+'.png')).read_bytes()==(s.run/(s.snap+cam+'.png')).read_bytes()
                b,a,_=frames(p)
                for key in ['agentview_z','agentview_T','agentview_K']:
                    assert np.array_equal(a[key],s.data[key])
                z['current_geometry']=measure(p,s.data)[2]
                z['geometry_note']='Visible RGB-D orange color proxy only. Identity and 3D containment are uncertain.'
                self.checked=True
            return z
    task=Live('K'+g,k)
    task.system=read(p/'0.request.json')['messages'][0]['content']
    put(task.slot/'source.json',dict(run=p.name,step=old[4]['result']['after']['steps'],forced=5))
    ids={}
    def model(d):
        i=sum(m['role']=='assistant' for m in d['messages'])
        if i>=5:
            assert task.checked
            return local(d)
        if i:
            z=json.loads(next(m['content'] for m in reversed(d['messages']) if m['role']=='tool'))
            o=old[i-1]['result']
            for x,y in [(o,z),(o.get('fresh_snapshot',{}),z.get('fresh_snapshot',{}))]:
                for key in ['id','snapshot_id']:
                    if key in x:ids[x[key]]=y[key]
            for x,y in zip(o.get('preview',{}).get('options',[]),z.get('preview',{}).get('options',[]),strict=True):
                assert x['contact_m']==y['contact_m']
                ids[x['preview_id']]=y['preview_id']
        r=read(p/f'{i}.response.json');r.pop('usage',None);r['origin']='forced_prefix'
        for tc in r['choices'][0]['message']['tool_calls']:
            for a,b in ids.items():tc['function']['arguments']=tc['function']['arguments'].replace(a,b)
        return r
    run(k,model=model,experiment=task)
    assert task.checked
if __name__=='__main__':
    for k,g in [('J4','JB'),('J5','JC'),('J5','JB'),('J4','JC')]:launch(k,g)
