#!/usr/bin/env python3
"""Read-only static EASG capture with a live D435 preview."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

import cv2
import numpy as np
import yaml

from run_readonly_robot_bridge import CachedCamera


def teaching_state(path):
    with path.open() as f:
        stamp = Path(f'/proc/self/fd/{f.fileno()}').stat().st_mtime_ns
        data = yaml.safe_load(f)
    q = [data['joints_rad'][f'joint_{i}'] for i in range(1, 8)]
    if not np.isfinite(q).all():
        raise ValueError('Non-finite joint feedback')
    return dict(position_rad=q, file_updated_unix_ns=stamp,
                source='gravity teaching state file; not a motor sample or ROS timestamp')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--first', default='baseline')
    parser.add_argument('--guide', type=Path, help='Overlay saved board reference pixels on the preview')
    args = parser.parse_args()
    args.directory.mkdir(exist_ok=False)
    camera = CachedCamera('216322071123', grounded=True)
    display = subprocess.Popen(['ffplay','-loglevel','warning','-f','rawvideo',
                                '-pixel_format','bgr24','-video_size','640x480','-framerate','30',
                                '-window_title','D435 right wrist RGB-D','-i','-'],stdin=subprocess.PIPE)
    request = args.directory/'capture_request.txt'
    state = Path('/tmp/openarm_right_arm_live_state.yaml')
    label = args.first
    guide_config = json.loads(args.guide.read_text()) if args.guide else {}
    guide = guide_config.get('centers_image_px', {})
    batch = []
    last_frame = None
    try:
        while display.poll() is None:
            if request.exists():
                label = request.read_text().strip()
                request.unlink()
                batch = []
                if not re.fullmatch(r'[a-z][a-z0-9_]{0,30}',label) or (args.directory/label).exists():
                    label = None
            try:
                _, ns, _, _, rgb, depth, meta = camera.fresh_frame()
            except RuntimeError:
                time.sleep(.03)
                continue
            if ns == last_frame:
                time.sleep(.005)
                continue
            last_frame = ns
            if label and depth is not None:
                joints = teaching_state(state)
                joints['file_update_minus_rgb_receive_ms'] = (joints['file_updated_unix_ns']-ns)/1e6
                batch.append((rgb, depth, dict(rgbd=meta, joints=joints)))
                if len(batch)==8:
                    dest=args.directory/label
                    dest.mkdir()
                    np.savez_compressed(dest/'rgbd.npz', bgr=np.stack([x[0] for x in batch]),
                                        aligned_depth_m=np.stack([x[1] for x in batch]))
                    cv2.imwrite(str(dest/'reference.png'), batch[3][0])
                    q=np.array([x[2]['joints']['position_rad'] for x in batch])
                    report=dict(frames=[x[2] for x in batch],joint_span_deg=np.degrees(np.ptp(q,axis=0)).tolist(),
                                depth_valid_fraction=[float(np.mean(np.isfinite(x[1])&(x[1]>0))) for x in batch],
                                tcp_direction_truth=False,extrinsic_review_status='extrinsic_review_missing',
                                usable_for_action=False)
                    (dest/'metadata.json').write_text(json.dumps(report,indent=2)+'\n')
                    print(label, 'saved', flush=True)
                    label=None
                    batch=[]
            if guide:
                preview = rgb.copy()
                for name, point in guide.items():
                    x, y = np.rint(point).astype(int)
                    color = (0, 255, 255) if name == 'CENTER' else (255, 255, 0)
                    cv2.drawMarker(preview, (x, y), color, cv2.MARKER_CROSS, 21, 2, cv2.LINE_AA)
                    cv2.putText(preview, name, (x+9, y-8), cv2.FONT_HERSHEY_SIMPLEX, .49, color, 2)
                legend = 'LIVE - align cube TOP center' if guide_config.get('points_refer_to_cube_top_center') else 'LIVE - marks on board plane'
                cv2.putText(preview, legend, (10, 26),
                            cv2.FONT_HERSHEY_SIMPLEX, .56, (0, 255, 255), 2)
            else:
                preview = rgb
            display.stdin.write(preview.tobytes())
    finally:
        display.stdin.close()
        camera.close()


if __name__=='__main__':
    main()
