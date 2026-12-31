"""Offline, independently exercise actual parsing and gallery actor on a recorded prefix."""
from base64 import b64decode
from contextlib import chdir
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch,PropertyMock
import sys

from .gallery import HistoryGallery
from .coverage import WindowCoverage
from .panda_region import ROOT, subset, save
from .check_coverage import accepted_size
from rua_r07bm.joint import git,stage


def main():
    repo=Path(__file__).resolve().parents[1]
    assert (repo/'rua_r07cm/gallery.py').read_bytes()==git('show','631e2b58:simulation/rua_r07cm/gallery.py')
    run,raw,manifest,reg,ev,es=subset('R07S205R','28e8092f')
    with TemporaryDirectory() as d,chdir(ROOT/'R01/a0'):
        work=Path(d)
        versions=stage(work)
        from rua_r05.sensors import SensorSession
        from rua_r05.workspace import Session
        class Test(WindowCoverage,HistoryGallery,SensorSession):
            pass
        s=object.__new__(Test)
        path=work/run
        path.mkdir()
        s.source='test'
        s.arm=SimpleNamespace(run=path)
        s.readonly=s.unknown=False
        s.diagnostic=None
        s.snapshot=None
        s.seen=set()
        s.active_task_event='fixture-consumer'
        events=[]
        def emit(self,kind,**data):
            events.append(dict(kind=kind,**data))
        def parse(req):
            calls=[dict(id=k,type='function',function=dict(name=name,arguments=json.dumps(args)))
                for k,name,args in req]
            return s.parse_calls(dict(finish_reason='tool_calls',message=dict(role='assistant',tool_calls=calls)),
                                 None, spatial=True)
        def ask(cid,args):
            base=deepcopy(args)
            [(c,n,p)]=parse([(cid,'sensor_history',args)])
            assert (c,n,p)==(cid,'sensor_history',args)
            s.extra=None
            r=s.actor(c,n,p)
            assert args==p==base
            pic=s.extra
            if pic and 'columns' in r:
                png=b64decode(pic['content'][1]['image_url']['url'].split(',')[1],validate=True)
                assert sha256(png).hexdigest()==r['image_sha256'] and accepted_size(png)
            return r,pic
        result=[]
        with patch.object(Session,'event',emit), patch.object(Session,'model_tools',new_callable=PropertyMock,
                                                    return_value=[]),patch('rua_r07cm.gallery.monotonic_ns',
                                                      return_value=es[-1]['wall_ns']):
            spec=s.model_tools[-1]['function']
            assert spec['name']=='sensor_history'
            args=dict(from_step=10,through_step=80)
            empty,pic=ask('empty',args)
            assert not pic and empty['status']=='not_started' and 'No published' in empty['reason']
            for n in [55,60,65]:
                key=f'r05-frame-{n}.npz'
                (path/key).write_bytes(raw[key])
            for w in ev['latest_window']:
                if w.get('start',100)>=66:
                    continue
                s.event('latest_window',**{k:v for k,v in w.items() if k not in ('id','kind','wall_ns')})
            for i,(p,expected) in enumerate([(args,[55,60,65]),(dict(from_step=60),[60,65]),
                    (dict(through_step=59),[55]),(dict(overview='robot0_eye_in_hand',**args),[55,60,65])]):
                r,pic=ask('range'+str(i),p)
                assert pic and r['steps']==expected and r['camera']==p.get('overview','agentview')
                assert r['execution_authorization'] is None and not r['executed'] and not r['action_snapshot']
                request,projection,receipt=events[-3:]
                assert projection['kind']=='gallery_prepared' and receipt['result']==r
                assert projection['consumer']=='fixture-consumer'
                assert all(x['producer']['task']==ev['current_user_task'][0]['id'] for x in projection['sources'])
                result.append(dict(actual_args=p,logged_args=request['args'],response=r))
            assert ask('directory',{})[0]['steps']==[55,60,65]
            exact,both=ask('exact',dict(step=60))
            assert exact['status']=='read' and len(both['content'])==3
            for i,p in enumerate([dict(step=60,**args),dict(from_step=True),dict(from_step=-1),
                                 dict(through_step=45),dict(overview=None),dict(from_step=3,through_step=2)]):
                r,pic=ask('bad'+str(i),p)
                assert r['status']=='not_started' and not pic
            mixed=parse([('idx','sensor_history',args),('write','move',{})])
            assert all(n=='invalid_batch' for c,n,a in mixed)
            reads=parse([('one','sensor_history',args),('two','sensor_history',dict(step=55))])
            assert [n for c,n,a in reads]==['sensor_history']*2
            assert s.snapshot is None and not s.unknown
        save('checks.json',dict(version=versions,manifest=manifest,
             actor='631e2b58',schema=spec,empty=empty,valid=result,write_mixed=mixed,read_only=reads))
        print('empty:',empty,'valid:',len(result),'mixed rejected; dual archive reads legal; schema default',
              'default' in spec['parameters']['properties']['overview'],flush=True)


if __name__=='__main__':
    main()
