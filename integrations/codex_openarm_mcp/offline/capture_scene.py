"""RealSense only. No ROS, robot commands or inference of current arm position."""
from pathlib import Path
import sys
import time
import json
import cv2
import numpy as np
import pyrealsense2 as rs


def capture(out, name, serial):
    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_device(serial)
    config.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
    config.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
    profile = pipeline.start(config)
    try:
        align = rs.align(rs.stream.color)
        for _ in range(30):
            pair = pipeline.wait_for_frames()
        received = time.time_ns()
        color = pair.get_color_frame()
        depth = pair.get_depth_frame()
        z = color.profile.get_extrinsics_to(depth.profile)
        intr = color.profile.as_video_stream_profile().intrinsics
        meta = dict(intrinsics={k:getattr(intr,k) for k in ('width','height','fx','fy','ppx','ppy','coeffs')},
                    depth_from_color=dict(z_row=list(z.rotation)[2::3], z_translation_m=z.translation[2]),
                    received_unix_ns=received, camera_serial=serial)
        meta['intrinsics']['model'] = str(intr.model)
        for key, frame in [('color',color), ('depth',depth)]:
            meta[key+'_timestamp_ms'] = frame.get_timestamp()
            meta[key+'_timestamp_domain'] = str(frame.get_frame_timestamp_domain())
        aligned = align.process(pair).get_depth_frame()
        values = np.asanyarray(aligned.get_data()).astype('<f4')*depth.get_units()
        assert cv2.imwrite(str(out/(name+'.png')), np.asanyarray(color.get_data()))
        np.save(out/(name+'.npy'), values)
        (out/(name+'.json')).write_text(json.dumps(meta,indent=2))
        print(name, received, np.mean(values>0),meta['color_timestamp_ms']-meta['depth_timestamp_ms'])
    finally:
        pipeline.stop()


if __name__ == '__main__':
    target = Path(sys.argv[1])
    target.mkdir(exist_ok=False)
    for camera, serial in [('d415','035622061159'),('d435','216322071123')]:
        capture(target,camera,serial)
