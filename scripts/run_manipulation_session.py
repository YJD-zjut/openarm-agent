#!/usr/bin/env python3
"""Single-entry OFFLINE closed-loop acceptance. Has NO hardware execution option."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'external/openarm_agent')]
from task_runtime.replay import build_replay
from task_runtime.evidence import ArchivedRGBDObserver
from openarm_agent.agent import run_manipulation


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--rgbd-replay',action='store_true')
    p.add_argument('--max-decisions',type=int,default=12)
    a=p.parse_args()
    if a.output.exists() and not a.resume:raise ValueError('choose_new_output_directory_or_explicit_resume')
    if a.resume and not (a.output/'session.sqlite').exists():raise ValueError('resume_session_missing')
    baseline=ROOT/'baselines/20261130_agent_grasp_lift_v1/snapshot/project'
    session,sim,memory=build_replay(a.output,baseline/'logs/agent_lift_20261130_01/scene_readback.json')
    if a.rgbd_replay:
        data=baseline/'results/agent_restart_20261130_1796009473715929446'
        session.observer=ArchivedRGBDObserver(a.output/'evidence',
            [data/'after_completed_closure',data/'after_lift_30mm'],robot_reader=sim.robot,
            scene_reader=memory.read)
    result=run_manipulation(session,max_decisions=a.max_decisions)
    frames=list(a.output.rglob('*.depth_f32le')) if a.rgbd_replay else []
    if a.rgbd_replay and (not result['state']['observation']['available'] or len(frames)!=16):
        raise RuntimeError('RGBD replay validation failed: raw depth frames not decoded')
    summary={'decoded_depth_frames':len(frames),'mode':'archived_RGBD_plus_Mock' if a.rgbd_replay else 'Mock',
        'physical_success_claim':False,'hardware_commands':0,'phase':result['state']['phase'],
        'agent_api_calls':0,'scripted_agent_decisions':len(session.decider.calls),
        'skill_internals':sim.calls,'world_ids':[o['id'] for o in memory.scene['world']['collision_objects']],
        'attached_ids':[o['object']['id'] for o in memory.scene['robot_state']['attached_collision_objects']],
        'session_db':str(a.output/'session.sqlite')}
    (a.output/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
    session.journal.close()
if __name__=='__main__':main()
