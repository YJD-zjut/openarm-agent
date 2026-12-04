"""Associate native gain state with CAN history using its source ROS stamp."""
import math


def review_gain_pairing(source_ros_ns, now_ros_ns, applied, commands):
    if not math.isfinite(applied) or not 60.5<=applied<=80:
        raise RuntimeError('Invalid native applied gain')
    age=(now_ros_ns-source_ros_ns)/1e9
    if not -.01<=age<=.10:
        raise RuntimeError('Native gain source timestamp missing/stale')
    candidates=[(wall,code) for wall,code in commands
                if source_ros_ns-30_000_000<=wall<=source_ros_ns+10_000_000]
    expected=int(applied*4095/500)
    matched=[(wall,code) for wall,code in candidates if abs(code-expected)<=1]
    if not matched:
        raise RuntimeError('Timestamp-paired native gain and CAN gain disagree')
    wall,code=min(matched,key=lambda x:(abs(x[1]-expected),abs(x[0]-source_ros_ns)))
    return dict(source_age_sec=age,source_ros_ns=source_ros_ns,
                paired_command_wall_ns=wall,paired_gain_code=code,
                expected_quantized_code=expected,
                note='Host clock association with one update-cycle tolerance; not motor sampling timestamp calibration.')
