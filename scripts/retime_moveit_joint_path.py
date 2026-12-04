"""Export a MoveIt joint path as a bounded CSV, without hardware I/O."""
import argparse
import json
from pathlib import Path
import numpy as np


def retime(points, speed=.02, acceleration=.02, period=.02):
    q = np.asarray(points, dtype=float)
    if q.ndim != 2 or q.shape[1] != 7 or len(q) < 2 or not np.isfinite(q).all():
        raise ValueError('Require finite Nx7 joint positions')
    if min(speed, acceleration, period) <= 0:
        raise ValueError('Require positive motion limits')
    rows = [np.r_[0., q[0]]]
    now = 0.
    # Stop at each waypoint. The straight joint-space segments are preserved.
    for start, end in zip(q, q[1:]):
        distance = float(np.max(abs(end-start)))
        duration = max(period, 1.875*distance/speed,
                       np.sqrt(5.774*distance/acceleration))
        ticks = int(np.ceil(duration/period))
        duration = ticks*period
        u = np.arange(1, ticks+1)/ticks
        blend = u**3*(10+u*(-15+6*u))
        segment = start + blend[:,None]*(end-start)
        rows.extend(np.column_stack((now+np.arange(1,ticks+1)*period,segment)))
        now += duration
    return np.asarray(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    packet = json.loads(args.input.read_text())
    expected = [f'openarm_right_joint{i}' for i in range(1,8)]
    if packet['joint_names'] != expected or packet.get('plan_only') is not True:
        raise ValueError('Unexpected MoveIt right arm path')
    data = retime([p['positions_rad'] for p in packet['points']])
    with args.output.open('x') as stream:
        np.savetxt(stream,data,delimiter=',',header='time_s,q1,q2,q3,q4,q5,q6,q7',comments='')
    print(json.dumps(dict(duration_sec=float(data[-1,0]),samples=len(data),
                          hardware_motion_sent=False)))


if __name__ == '__main__':
    main()

