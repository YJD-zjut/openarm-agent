import json,unittest
from pathlib import Path
from r03c_velocity import Velocity,np,mj
class TestVelocity(unittest.TestCase):
    def test_trace(self):
        n=0
        for k in ('C15','C17-old','C17-pd'):
            root=Path('r03c_data')
            p=Path(json.loads((root/'inventory.json').read_bytes())[k]['root'])
            calc=Velocity(p/'actual.xml')
            m=calc.m
            d=mj.MjData(m)
            for l in (root/k/'evaluation/trace.jsonl').read_bytes().splitlines():
                x=json.loads(l)['state']
                d.qpos[:]=x[1:m.nq+1]
                d.qvel[:]=x[m.nq+1:]
                mj.mj_forward(m,d)
                v=np.zeros(6)
                mj.mj_objectVelocity(m,d,mj.mjtObj.mjOBJ_SITE,calc.site,v,0)
                np.testing.assert_allclose(calc.sample(d.qpos[:7],d.qvel[:7]),v[3:],atol=1e-10,rtol=0)
                n+=1
        self.assertEqual(n,183)
        for bad in [np.zeros(6),np.full(7,np.nan),d.qvel]:
            with self.assertRaises(ValueError):calc.sample(d.qpos[:7],bad)
