"""Offline encoder-FK and commanded-FK comparison; no physical integration."""
import json
import os
import sys
from pathlib import Path

import numpy as np
from backend import fk, mj
from model import make


def audit(path):
    path = Path(path)
    config = json.loads((path/'config.json').read_text())
    model = make(config)
    data = mj.MjData(model)
    raw = np.load(path/'physics.npz')
    stages = json.loads((path/'stages.json').read_text())
    results = []
    for index, stage in enumerate(stages):
        if stage['label'] != 'alignment':
            continue
        start = stage['initial_time']
        end = stages[index+1]['initial_time'] if index+1<len(stages) else float('inf')
        ids = np.flatnonzero((raw['time']>=start)&(raw['time']<end))
        measured=[]; commanded=[]
        for row in ids:
            data.qpos[:] = raw['qpos'][row]
            mj.mj_kinematics(model,data)
            measured.append(fk(data)[:3,3].copy())
            data.qpos[9:16] = raw['ctrl'][row,8:15]
            mj.mj_kinematics(model,data)
            commanded.append(fk(data)[:3,3].copy())
        if not len(ids):raise ValueError('no archived alignment samples')
        measured=np.array(measured);commanded=np.array(commanded)
        a=np.array(stage['initial_tcp'])[:3,3]
        b=np.array(stage['nominal_tcp'])[:3,3]
        direction=b-a
        def line_distance(points):
            fraction=np.clip((points-a)@direction/(direction@direction),0,1)
            return np.linalg.norm(points-a-fraction[:,None]*direction,axis=1)
        results.append(dict(stage=stage['label'],samples=len(ids),
            sample_interval_s=raw['time'][ids[[0,-1]]].tolist(),
            nominal_start_m=a.tolist(),nominal_goal_m=b.tolist(),
            actual_max_distance_to_endpoint_line_m=float(line_distance(measured).max()),
            command_max_distance_to_endpoint_line_m=float(line_distance(commanded).max()),
            actual_command_max_tcp_difference_m=float(np.linalg.norm(measured-commanded,axis=1).max()),
            original_peak_joint_tracking_rad=stage['peak_joint_tracking_rad'],
            meaning='Endpoint-line deviation is descriptive; original native controller interpolates joints, not a promised Cartesian line. Commanded FK is not a physical trajectory or external measurement.'))
    return dict(run=path.name,results=results,integrations=0,model_calls=0)


if __name__=='__main__':
    result=[audit(path) for path in sys.argv[1:]]
    Path(os.environ['R04_OUTPUT'],'path.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
