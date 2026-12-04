"""Run the DeepSeek visual task with a MockGateway, including optional real read-only inputs."""
import argparse
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import time

from openarm_agent.agent import run_visual_task
from openarm_agent.local_geometry import LocalGeometry
from openarm_agent.mock_gateway import MockGateway
from openarm_agent.observation_client import ObservationClient
from openarm_agent.vlm import DeepSeekBackend
from tests_support_visual import fixture_snapshot

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / 'results/deepseek_real_stage1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--live-readonly', action='store_true')
    parser.add_argument('--provider', choices=['deepseek','gpt'], default='deepseek')
    parser.add_argument('--grasp-config', type=Path,
                        help='Opt-in coarse-target RGB-D preview; no hardware execution')
    args = parser.parse_args()
    if args.grasp_config and not args.live_readonly:
        parser.error('--grasp-config requires --live-readonly; saved RGB-D uses replay_object_grasp_pipeline.py')
    if args.live_readonly:
        from controllers.serial_chain_kinematics import SerialChainKinematics
        model = SerialChainKinematics.from_urdf_file(
            ROOT/'generated/v10_bimanual_stock_gravity.urdf', 'right')

        def fk(joints):
            expected = [f'openarm_right_joint{i}' for i in range(1, 8)]
            if joints['name'] != expected:
                raise ValueError('unexpected_FK_joint_order')
            return {'frame_id': 'openarm_body_link0', 'tcp_frame': 'openarm_right_hand_tcp',
                    'encoder_fk_only': True, 'T_base_tcp': model.forward(joints['position']).tolist()}

        clients = {p: ObservationClient(camera=c, fk=fk, rgbd=args.grasp_config is not None)
                   for p, c in [('global', 'd415'), ('local', 'd435')]}

        def source(phase, timeout):
            return clients[phase].observe(timeout=timeout)

        geometry = None
    else:
        global_frame = RUNS/'1795849515487518132/d415.jpg'
        local_before = RUNS/'align_proposal_1795851534919035996/0.jpg'
        local_after = RUNS/'operator_grasp_reference_1795851256646157276/open_review/0.jpg'
        frames = iter([local_before, local_after])

        def source(phase, timeout):
            cam = 'd415' if phase == 'global' else 'd435'
            path = global_frame if phase == 'global' else next(frames, local_after)
            return replace(fixture_snapshot(cam), images={cam: path.read_bytes()})

        geometry = LocalGeometry(((-1.9, 1.7), (1.6, 1.3)), (0.,)*7,
                                 fixture_snapshot('d435').captured_at + timedelta(minutes=5),
                                 'synthetic-d435', (500, 227), True, True, 0.)
    reference_path = RUNS/'operator_grasp_reference_1795851256646157276/open_review/0.jpg'
    gateway = MockGateway(visual_observe=source, visual_target='red_block')
    preparer = None
    refresher = None
    if args.grasp_config:
        import numpy as np
        import yaml
        from openarm_agent.grasp_preparation import GraspPreparer
        calibration = ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml'
        hand_camera = np.array(yaml.safe_load(calibration.read_text())['calibration']['T_ee_camera']['matrix'])
        shift = np.eye(4);shift[2,3] = -.067
        def camera_geometry(snapshot):
            if snapshot.camera_id != 'd435':
                raise ValueError('this_profile_has_no_D415_base_transform')
            return {'T_base_camera':np.asarray(snapshot.tcp_fk['T_base_tcp'])@shift@hand_camera,
                    'verified':False,'source':str(calibration)+'; current-pose physical review outstanding'}
        preparer = GraspPreparer(yaml.safe_load(args.grasp_config.read_text()),camera_geometry)
        from openarm_agent.proposal_refresh import ProposalRefresher
        refresher = ProposalRefresher(preparer.config)
    if args.provider == 'gpt':
        from openarm_agent.vlm import GPTBackend
        backend = GPTBackend()
    else:
        backend = DeepSeekBackend()
    result = run_visual_task('抓取桌面上的红色方块并抬升。', gateway, backend,
                             geometry, args.output, simulate=True, max_cycles=3,
                             diagnostic_local=args.live_readonly,
                             reference_image=None if preparer else reference_path.read_bytes(),
                             grasp_preparer=preparer,proposal_refresher=refresher)
    print(result['outcome'], [request.skill.value for request in gateway.visual_actions])


if __name__ == '__main__':
    main()
