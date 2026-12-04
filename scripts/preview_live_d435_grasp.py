"""Read one paired D435 observation and generate a non-executable grasp diagnostic."""
import argparse
import base64
import json
from pathlib import Path
from urllib.request import urlopen
import zlib

import cv2
import numpy as np
import yaml

from controllers.serial_chain_kinematics import SerialChainKinematics
from openarm_agent.vlm import DeepSeekBackend
from planning.prepare_grasp import preview_recovered_top

ROOT = Path(__file__).resolve().parents[1]


def depth_diagnostics(jpeg, depth):
    """Compare raw aligned depth coverage without using color as grasp geometry."""
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.shape[:2] != depth.shape:
        raise ValueError('rgb_depth_shape_mismatch')
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    hue, saturation, value = cv2.split(hsv)
    red = ((hue <= 10) | (hue >= 170)) & (saturation >= 90) & (value >= 45)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(red.astype(np.uint8))
    valid = np.isfinite(depth) & (depth > 0)
    report = {'full_frame_valid_fraction': float(valid.mean())}
    if len(stats) > 1:
        component = int(1 + np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        x, y, w, h, area = map(int, stats[component])
        if area >= 120:
            mask = labels == component
            height, width = depth.shape
            report.update(red_component_bbox_px=[x, y, x+w-1, y+h-1],
                          red_component_pixels=area,
                          red_component_valid_fraction=float(valid[mask].mean()),
                          red_component_touches_image_border=(
                              x == 0 or y == 0 or x+w == width or y+h == height))
    return report


def observe_recovery(out, jpeg, backend, report):
    """Request a bounded observation strategy. Only the read-only observation is available."""
    with urlopen('http://127.0.0.1:18765/observation/global', timeout=5) as response:
        global_packet = json.load(response)
    image = global_packet['image']
    d415 = base64.b64decode(image.pop('data_base64'), validate=True)
    (out/'d415.jpg').write_bytes(d415)
    (out/'global_observation.json').write_text(json.dumps(global_packet, indent=2))
    prompt = (
        'Recover observation for grasping a red cube. Image 1 is chest D415 global RGB, '
        'image 2 is right wrist D435 local RGB. Local failure: ' + report['reason'] +
        '. These are separate captures. Return JSON with global_target_visible (boolean), '
        'local_issue (cropped, occluded, not_visible, insufficient_depth, or uncertain), '
        'next_skill (observe_global, request_viewpoint_change, or stop), and reason. '
        'Use observe_global only if global target identity is unresolved. '
        'Request a changed viewpoint if it could recover local visibility or depth. '
        'No verified local viewpoint movement is offered. Do not propose coordinates.'
    )
    decision, _ = backend.complete(prompt, images=[d415, jpeg], max_tokens=200)
    skill = decision.get('next_skill')
    if (skill not in ('observe_global', 'request_viewpoint_change', 'stop')
            or decision.get('local_issue') not in
            ('cropped', 'occluded', 'not_visible', 'insufficient_depth', 'uncertain')
            or type(decision.get('global_target_visible')) is not bool):
        raise ValueError('invalid_observation_recovery_decision')
    return {'decision': decision, 'execution_authorized': False,
            'status': ('blocked_no_verified_viewpoint_skill'
                       if skill == 'request_viewpoint_change' else 'observation_only')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--review-recovery', action='store_true')
    parser.add_argument('--replay-frame', type=Path, help='Prefix of saved .json/.jpg/.npy files')
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True)
    if args.replay_frame:
        packet = json.loads(args.replay_frame.with_suffix('.json').read_text())
        jpeg = args.replay_frame.with_suffix('.jpg').read_bytes()
        depth = np.load(args.replay_frame.with_suffix('.npy'))
    else:
        with urlopen('http://127.0.0.1:18765/observation/local_rgbd', timeout=5) as response:
            packet = json.load(response)
        jpeg = base64.b64decode(packet['image'].pop('data_base64'), validate=True)
        intr = packet['rgbd']['intrinsics']
        size = (intr['height'], intr['width'])
        depth = np.frombuffer(zlib.decompress(base64.b64decode(
            packet.pop('depth_m_f32le_zlib_base64'), validate=True)), dtype='<f4').reshape(size)
    image, meta, joints = (packet[k] for k in ('image', 'rgbd', 'joint_state'))
    if (image['camera_serial'] != '216322071123'
            or image['received_unix_ns'] != meta['received_unix_ns']
            or joints['name'] != [f'openarm_right_joint{i}' for i in range(1, 8)]):
        raise ValueError('unexpected RGB-D camera, frame or joints')
    (out/'rgb.jpg').write_bytes(jpeg)
    np.save(out/'depth_m.npy', depth)
    model = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf', 'right')
    tcp = model.forward(joints['position'])
    source = ROOT/'results/EASG-E03/new_handeye_20261127/candidate_hand.yaml'
    calibration = yaml.safe_load(source.read_text())['calibration']
    if calibration['ee_frame'] != 'openarm_right_hand':
        raise ValueError('Unexpected hand-eye parent frame')
    hand = np.asarray(calibration['T_ee_camera']['matrix'], dtype=float)
    tcp_from_hand = np.eye(4)
    tcp_from_hand[2,3] = -.067
    base_camera = tcp @ tcp_from_hand @ hand
    packet.update(T_base_tcp=tcp.tolist(), candidate_T_base_camera=base_camera.tolist(),
                  extrinsic_source=str(source), extrinsic_verified=False)
    (out/'observation.json').write_text(json.dumps(packet, indent=2))
    backend = DeepSeekBackend()
    prompt = ('Select the red cube for a top-down grasp. Return JSON with skill '
              '"prepare_grasp", grasp_mode "top_down", and bbox_1000 [left, top, right, bottom] '
              'for the ENTIRE red cube, normalized 0 to 1000. Include all visible faces. '
              'If absent or unidentifiable return skill "observe" and bbox_1000 null.')
    report = {'execution_authorized': False, 'revision': packet['revision'],
              'depth_diagnostics': depth_diagnostics(jpeg, depth),
              'geometry_blockers': ['current_camera_to_base_geometry_unverified',
                                    'physical_contact_center_unmeasured']}
    try:
        answer, _ = backend.complete(prompt, images=[jpeg], max_tokens=180)
        if answer.get('skill') != 'prepare_grasp' or answer.get('grasp_mode') != 'top_down':
            raise ValueError('target_not_selected')
        if report['depth_diagnostics'].get('red_component_touches_image_border'):
            raise ValueError('red_target_extent_touches_image_border')
        cfg = yaml.safe_load((ROOT/'config/standard_top_down_grasp.yaml').read_text())
        bgr = cv2.imdecode(np.frombuffer(jpeg,np.uint8),cv2.IMREAD_COLOR)
        report.update(preview_recovered_top(bgr, depth, meta, answer.get('bbox_1000'), cfg,
                                           revision=packet['revision'], camera_to_base=base_camera,
                                           geometry_verified=False, current_tcp=tcp))
        if 'recovered_top' in report:
            face = report['recovered_top']
            cv2.polylines(bgr,[np.rint(face['polygon_px']).astype(np.int32)],True,(0,255,255),2)
            cv2.imwrite(str(out/'automatic_top.jpg'),bgr)
    except (OSError, ValueError, TypeError) as error:
        report.update(status='observe', reason=str(error))
    finally:
        report['model_call'] = backend.last_call
        if args.review_recovery and report.get('status') == 'observe':
            try:
                report['recovery'] = observe_recovery(out, jpeg, backend, report)
            except (OSError, ValueError, KeyError, TypeError) as error:
                report['recovery'] = {'status': 'failed', 'reason': str(error)}
            report['recovery']['model_call'] = backend.last_call
        (out/'preview.json').write_text(json.dumps(report, indent=2))
    print({key: value for key, value in report.items() if key != 'model_call'})


if __name__ == '__main__':
    main()
