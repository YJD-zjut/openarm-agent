"""F096. Fast controls via unittest, paired recorded-snapshot check via -m."""
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from unittest import TestCase
from unittest.mock import patch
import numpy as np

from rua_r08m.foundation.native import query_state
from .desktop import local_actor
from .episode_check import check
from .seed_probe import body, inputs, library


def bound(snapshot, *, seeded=True):
    cfg,sid,items,q,_=snapshot
    model=local_actor(geometry='seeded' if seeded else 'batch').sim_class
    s=object.__new__(model)
    vars(s).update(vars(body(cfg,sid,q)))
    s.locked=False
    s.ops=[]
    s.focus=s.latest=None
    s.previews={}
    s.stamp=sid
    s.views={'d415':items}
    s.scene_state=(s.d.time,s.d.qpos.tobytes(),0)
    return s


class Contract(TestCase):
    def test_same_abilities(self):
        for fixture in ['ordinary','delivery-pulse']:
            a,b=[local_actor(geometry=g,fixture=fixture) for g in ['batch','seeded']]
            self.assertEqual(a.setup(),b.setup())
            self.assertEqual(a.writes,b.writes)
            self.assertEqual(a.system,b.system)
            for name in ['dispatch','arm_contact','preview','orientations','clearance']:
                self.assertIs(getattr(a.sim_class,name),getattr(b.sim_class,name))

    def test_refusals(self):
        from types import SimpleNamespace
        from .seeded import Fill
        class Dummy:
            def prepare_grasp_preview(self,*a,**kw):
                if self.reason=='mutated':
                    self.d.time+=.1
                self.candidates.append(dict(snapshot_id='sn',stage='contact_ik',rejected='ik'))
                raise ValueError('not open' if self.reason=='open' else 'candidate_search_exhausted')
            def current(self,sid):
                if self.reason=='stale':
                    raise ValueError('stale_snapshot')
        class Trial(Fill,Dummy):pass
        with patch('rua_r08f.seeded.Chain') as chain:
            for case in ('open','locked','allowed','payload','mutated','stale','plans','budget'):
                with self.subTest(reason=case):
                    s=Trial()
                    s.reason=case
                    s.ops=[]
                    s.d=SimpleNamespace(time=0,ctrl=np.zeros(1),qpos=np.zeros(1),qvel=np.zeros(1))
                    s.snap='sn'
                    s.locked=case=='locked'
                    s.view_plans={}
                    s.plans={'old':True} if case=='plans' else {}
                    s.candidates=[]
                    s.planner=SimpleNamespace(allowed=0 if case=='allowed' else None,
                                              payload=1 if case=='payload' else None)
                    with self.assertRaises(ValueError):
                        s.prepare_grasp_preview(item={'top':[]},alternatives=True,
                                                **({'budget':2} if case=='budget' else {}))
            chain.assert_not_called()


def paired():
    # Actual camera extrinsic verifies the projected wrist border in ViewBody.
    library()
    base=Path('rua_r08f/OF088')
    directory=Path('runs')/json.loads((base/'report.json').read_bytes())['run']
    first=inputs('088')
    other=inputs('090')
    cfg,sid,items,q,ref=first
    record=directory/(sid+'.json')
    check(sha256(record.read_bytes()).hexdigest()+'  '+str(record)
          in (base/'originals.sha256').read_text().splitlines(),'extrinsics digest')
    wrist=np.array(json.loads(record.read_bytes())['frames']['d435']['T_base_optical'])
    both=[dict(r,snapshot_id=sid) for r in other[-1]]
    check(items==other[2] and np.array_equal(q,other[3]),'paired source')
    summaries=[]
    for index in range(2):
        old=bound(first,seeded=False)
        new=bound(first)
        for s in (old,new):
            s.frames={'d435':(None,None,wrist)}
        for step in (1,2):
            observations=[]
            for s in (old,new):
                before=query_state(s)
                prior=set(s.plans)
                offset=len(s.candidates)
                start=perf_counter()
                try:
                    v=s.preview(sid,'d415',index)
                except ValueError as exc:
                    if str(exc)!='candidate_search_exhausted':raise
                    v={'options':[]}
                secs=perf_counter()-start
                check(before==query_state(s) and not s.d.time,'write')
                opts=[]
                for x in v['options']:
                    key=x.pop('preview_id')
                    check(s.previews[key]==(sid,'d415',index) and s.plans[key][0]==sid,'preview binding')
                    opts.append(x)
                check(prior.issubset(s.plans) and len(s.plans)==len(prior)+len(opts),'scratch plan loss')
                rows=s.candidates[offset:]
                observations.append(dict(regular=sum('source' not in r for r in rows),
                      extra=Counter(r['stage'] for r in rows if r.get('source')=='kdl'),
                      options=opts,seconds=secs))
            check(old.search_rng.bit_generator.state==new.search_rng.bit_generator.state,'rng')
            original=json.loads(json.dumps(old.candidates))
            check(original==json.loads(json.dumps([r for r in new.candidates if 'source' not in r])),'prefix')
            if index==0:
                check(original==(ref if step==1 else both),'historical equivalence')
                if step==1:
                    check(len(observations[1]['options'])==1 and not observations[0]['options'],'yellow')
                else:
                    check(observations[0]['options']==observations[1]['options'] and not observations[1]['extra'],'old hit')
            else:
                check(not any(r['options'] for r in observations),'blue counterexample')
            summaries.append(dict(surface=index,query=step,batch=observations[0],seeded=observations[1]))
    return dict(sources=['OF088','OF090'],historical_yellow_rows=[len(ref),len(both)],
                regular_rows_and_rng_preserved=True,unchanged_state_and_existing_plan_ids=True,
                physical_steps=0,requests=0,scope='Static original surface and current wrist projection only',
                pairs=summaries)


if __name__=='__main__':
    print(json.dumps(paired(),indent=1,allow_nan=False))
