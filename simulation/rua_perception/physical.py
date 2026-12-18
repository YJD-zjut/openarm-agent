"""Isolated serial OpenArm experiments reusing study, Sim guards and evaluator."""
import argparse
import json
import urllib.request
from pathlib import Path
import subprocess
import numpy as np
from scipy.spatial.transform import Rotation
from study import Sim, SCENES, SYSTEM, TASK, declarations, perform, run, put, K, mj, fk
from rua_perception.observation import Identity, Observation
from rua_perception.professional import TOOL, delegate
from rua_perception.state import SelfWorld


class Sensors(Sim):
    def __init__(self, cfg):
        self.memory = SelfWorld()
        self.cameras_by_id = {}
        super().__init__(cfg)

    def get_robot_snapshot(self):
        packet = super().get_robot_snapshot()
        tcp = fk(self.d)
        jac = np.zeros((3, self.m.nv))
        mj.mj_jacBody(self.m, self.d, jac, None, self.m.body('openarm_right_hand_tcp').id)
        sid = self.snap
        body = dict(state_id=sid, body_id='openarm_v1_sim', frame='base',
                    time_s=float(self.d.time), tcp_m=tcp[:3,3].tolist(),
                    quat_xyzw=Rotation.from_matrix(tcp[:3,:3]).as_quat().tolist(),
                    velocity_m_s=(jac @ self.d.qvel).tolist(),
                    joints=packet['joint_state'], joint_velocity=self.d.qvel[:18].tolist(),
                    finger_slides_m=self.d.qpos[16:18].tolist())
        self.memory.record_body(body)
        for name, (rgb,z,T) in self.frames.items():
            k = K[name]
            intr = np.array([[k['fx'],0,k['ppx']-.5],[0,k['fy'],k['ppy']-.5],[0,0,1.]])
            obs = Observation(Identity(sid,sid,name,body['time_s'],'base','OpenArm MuJoCo'),
                              rgb,z,intr,T,dict(state_id=sid,time_s=body['time_s']))
            self.memory.attach(obs)
            self.cameras_by_id[sid,name] = obs
        put(self.run/(sid+'.body.json'), self.memory.body(sid))
        packet.update(tcp_velocity_base_m_s=body['velocity_m_s'],finger_slides_m=body['finger_slides_m'])
        return packet


class Episode:
    sim_class = Sensors
    system = SYSTEM + ' segment可按文字查询最近有效快照中的可见区域，区域不是物体真值。仿真在工具之间暂停。'

    def __init__(self, key):
        self.key = key

    def setup(self):
        task = TASK if self.key!='S09' else '请用右臂自主抓取桌面上的红色方块，抬离桌面后放到Base平面坐标(0.30,-0.09)米为中心、半径0.015米的桌面区域，释放并撤离，确认结果。'
        return dict(SCENES[self.key],seed=31,search_seed=3,case=self.key),declarations('D')+[TOOL],task,12

    def begin(self, sim, hist, ev):
        put(sim.run/'registration.json',dict(code=subprocess.check_output(
            ['git','rev-parse','HEAD'],cwd=Path(__file__).parent,text=True).strip(),
            model='Qwen3.5-4B native21+boolean+query_tiles(512); 512 generated, 16384 context',
            budget='12 responses as study; independent case, no retry',task=hist[-1]['content'],
            scoring='evaluate.py placed for S09, red_lift_hold otherwise; report other_disturbance',
            scope='exploratory serial sim; developer composite execution != model planning'))
        return hist

    def call(self, sim, n, a, ev):
        if n=='segment':
            if not sim.snap:
                raise ValueError('fresh snapshot required')
            obs=sim.cameras_by_id[sim.snap,a['camera']]
            return delegate(obs,a['queries'],sim.run/f'segment-{len(ev["calls"])}')[0]
        return perform(sim,n,a,'D',ev)


def infer(data):
    req=urllib.request.Request('http://127.0.0.1:18439/infer',data=json.dumps(data).encode(),
                               headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=300) as response:
        return json.load(response)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case',choices=['S01','S04','S09'])
    a=p.parse_args()
    folder=run('DM-'+a.case,model=infer,experiment=Episode(a.case),limit=512)
    from evaluate import evaluate
    print(evaluate(folder),flush=True)
