"""Offline evaluation sidecar on identical frozen integration states only."""
import hashlib,json
from pathlib import Path

import numpy as np
from backend import mj
from rua_r04.live import Live,Active
from rua_r04.witness import developer


class Paired(Live):
    def sample(self):
        super().sample()
        private=self.run/'evaluation'
        private.mkdir(exist_ok=True)
        for e in self.stream.log[-len(self.watch_views):]:
            assert e['time_s']==self.sensor_data.time
            name=e['camera']
            # Separate render pass. Only the evaluator can read these IDs.
            self.renderer.enable_segmentation_rendering()
            try:
                self.renderer.update_scene(self.sensor_data,camera=name)
                ids=self.renderer.render()
            finally:
                self.renderer.disable_segmentation_rendering()
            arrays={}
            for key in ('block0','block1'):
                arrays[key]=(ids[:,:,0]==self.m.geom(key).id)&(ids[:,:,1]==mj.mjtObj.mjOBJ_GEOM)
            f=private/e['file']
            np.savez_compressed(f,**arrays)
            with (private/'links.jsonl').open('a') as h:
                print(json.dumps(dict(evidence=e['evidence'],state=e['state_id'],camera=name,
                                      file=f.name,sha256=hashlib.sha256(f.read_bytes()).hexdigest())),file=h)


class Fixture(Active):
    sim_class=Paired


if __name__=='__main__':developer(Fixture)
