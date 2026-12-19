"""Out of band pre-integration geometry: never a planning or scoring input."""
import gzip
import json
import mujoco as mj
from plan import PADS,contact_name


class Sweep:
    def _integrate(self):
        m,d = self.m,self.d
        if not hasattr(self,'sweep'):
            self.sweep = gzip.open(self.run/'sweep.jsonl.gz','wt',compresslevel=2)
            hand = sorted(PADS|{'openarm_right_hand_collision'})
            targets = [j for j in range(m.ngeom) if contact_name(m,j) in (*self.layout,'front_table')]
            self.pairs = [(m.geom(n).id,j) for n in hand for j in targets]
            print(json.dumps([(m.geom(i).name,m.geom(j).name) for i,j in self.pairs]),file=self.sweep)
        t = d.time
        super()._integrate()  # implicitfast retained pre-step geom_xpos, like Observer
        gaps = [mj.mj_geomDistance(m,d,i,j,float('inf'),None) for i,j in self.pairs]
        print(json.dumps([t,*gaps],allow_nan=False),file=self.sweep)

    def close(self):
        self.sweep.close()
        super().close()
