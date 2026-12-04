"""Fixed-camera RGB-D recorder only. No ROS/CAN imports or robot commands."""
import argparse,json,time
from pathlib import Path
import cv2
import numpy as np
import pyrealsense2 as rs

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--seconds',type=float,default=110);p.add_argument('--serial',default='035622061159');p.add_argument('--width',type=int,default=640);p.add_argument('--height',type=int,default=480);a=p.parse_args()
    if not 0<a.seconds<=150:p.error('Bounded recording: 0<seconds<=150')
    a.output.mkdir(exist_ok=False,parents=True);pipe=rs.pipeline();cfg=rs.config();cfg.enable_device(a.serial);cfg.enable_stream(rs.stream.color,a.width,a.height,rs.format.bgr8,30);cfg.enable_stream(rs.stream.depth,a.width,a.height,rs.format.z16,30)
    frames=(a.output/'frames.jsonl').open('x',buffering=1);profile=None;count=0
    try:
        profile=pipe.start(cfg);align=rs.align(rs.stream.color)
        for _ in range(30):pipe.wait_for_frames(3000)
        intr=profile.get_stream(rs.stream.color).as_video_stream_profile().intrinsics
        info={'serial':a.serial,'camera_name':profile.get_device().get_info(rs.camera_info.name),'depth_scale':profile.get_device().first_depth_sensor().get_depth_scale(),'intrinsics':dict(width=intr.width,height=intr.height,fx=intr.fx,fy=intr.fy,ppx=intr.ppx,ppy=intr.ppy,model=str(intr.model),coeffs=list(intr.coeffs)),'robot_commands_sent':False,'camera_motion_measurement_status':'Unprocessed images only; no FK or commanded displacement used as ground truth'}
        (a.output/'metadata.json').write_text(json.dumps(info,indent=2)+'\n');start=time.monotonic();nextsave=start
        while time.monotonic()-start<a.seconds:
            fs=align.process(pipe.wait_for_frames(3000));c=fs.get_color_frame();d=fs.get_depth_frame();host=time.monotonic();wall=time.time_ns()
            if not c or not d:raise RuntimeError('Missing RGB-D frame')
            if host<nextsave:continue
            name=f'{count:05d}';rgb=np.asanyarray(c.get_data());depth=np.asanyarray(d.get_data())
            if not cv2.imwrite(str(a.output/f'{name}.jpg'),rgb,[cv2.IMWRITE_JPEG_QUALITY,95]):raise IOError('RGB save failed')
            
            if not cv2.imwrite(str(a.output/f'{name}_depth.png'),depth,[cv2.IMWRITE_PNG_COMPRESSION,1]):raise IOError('Depth save failed')
            frames.write(json.dumps({'index':count,'host_monotonic':host,'host_wall_ns':wall,'camera_ms':c.get_timestamp(),'domain':str(c.get_frame_timestamp_domain()),'frame_number':c.get_frame_number(),'depth_camera_ms':d.get_timestamp(),'rgb':name+'.jpg','depth':name+'_depth.png'})+'\n');count+=1;nextsave=host+.095
    finally:
        if profile is not None:pipe.stop()
        frames.close()
        (a.output/'outcome.json').write_text(json.dumps({'frames_saved':count,'robot_commands_sent':False,'recording_only':True},indent=2)+'\n')
    print('Fixed D415 observation saved',count,'frames')

if __name__=='__main__':main()
