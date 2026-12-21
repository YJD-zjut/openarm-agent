"""Matched RB32A/C with voluntary access to ordinary controller snapshots."""
import sys
from rua_r04b.review import SnapshotArchive
from rua_r04b.interval import Interval
from rua_r04b.decision import Service,run

class Review(SnapshotArchive,Interval):
    def call(self,s,n,a,ev):
        old=set(s.cameras_by_id)
        result=super().call(s,n,a,ev)
        if n!='get_robot_snapshot' and len(s.cameras_by_id)>len(old):
            result=dict(result,archived_frames=self.available_since(s,old))
        return result

if __name__=='__main__':
    tag,mode,gpu=sys.argv[1:]
    if tag=='check':
        from types import SimpleNamespace
        for case in ('change','constant'):
            old=Interval(case)
            new=Review(case)
            cfg,tools,prompt,limit=new.setup()
            assert old.setup()==(cfg,tools[:-2],prompt,limit)
            assert old.system==new.system and new.sim_class==old.sim_class
            for size in (0,1,2):
                s=SimpleNamespace(ops=[None]*size,cameras_by_id={})
                exposed=new.tools_for(s,tools)
                for name in ('snapshot_catalog','review_snapshot'):
                    assert name in {x['function']['name'] for x in exposed}
                assert new.call(s,'snapshot_catalog',{},None)['frames']==[]
                assert not new.call(s,'review_snapshot',dict(snapshot_id='x',camera='d415'),None)['dispatched']
            print(case,len(tools),prompt)
    else:
        print(run(tag,model=Service(262144,port=18940+int(gpu),thinking=False,timeout=None),
                  experiment=Review(mode),effort='low',limit=None))
