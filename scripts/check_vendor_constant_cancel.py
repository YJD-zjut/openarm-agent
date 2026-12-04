#!/usr/bin/env python3
"""One constant-position cancel observation; no motion targets or hold replacement."""

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from alignment.vendor_cancel_preflight import review
from alignment.task_trial_contract import goal_uuid_values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    stream = args.output.open('x')

    import rclpy
    from rclpy.node import Node
    from rclpy.action import ActionClient
    from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
    from sensor_msgs.msg import JointState
    from control_msgs.msg import JointTrajectoryControllerState
    from control_msgs.action import FollowJointTrajectory
    from action_msgs.msg import GoalStatusArray
    from alignment.supported_cancel import constant_reference_goal
    from alignment.jtc_exit_transport import JtcExitTransport

    rclpy.init()
    node = Node('vendor_constant_cancel_check')
    names = [f'openarm_right_joint{i}' for i in range(1, 8)]
    both = [f'openarm_{side}_joint{i}' for side in ['left', 'right'] for i in range(1, 8)]
    action = '/right_joint_trajectory_controller/follow_joint_trajectory'
    latest, active = {}, set()
    handle, client, terminal = None, None, None

    def log(event):
        stream.write(json.dumps(dict(time=time.monotonic(), **event), allow_nan=False) + '\n')
        stream.flush()

    def stamp(msg):
        return msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9

    def actual(msg):
        if all(n in msg.name for n in both) and len(msg.position) == len(msg.name):
            latest.update(q=[float(msg.position[msg.name.index(n)]) for n in names],
                          both_arms=[float(msg.position[msg.name.index(n)]) for n in both],
                          actual_stamp=stamp(msg), actual_received=time.monotonic())

    def reference(msg):
        if all(n in msg.joint_names for n in names) and len(msg.reference.positions) == len(msg.joint_names):
            latest.update(reference=[float(msg.reference.positions[msg.joint_names.index(n)]) for n in names],
                          reference_stamp=stamp(msg), reference_received=time.monotonic())

    def status(msg):
        active.clear()
        active.update(bytes(s.goal_info.goal_id.uuid) for s in msg.status_list if s.status in (1, 2, 3))

    node.create_subscription(JointState, '/joint_states', actual, 10)
    node.create_subscription(JointTrajectoryControllerState,
                             '/right_joint_trajectory_controller/controller_state', reference, 10)
    node.create_subscription(GoalStatusArray, action + '/_action/status', status,
                             QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                                        reliability=ReliabilityPolicy.RELIABLE))

    def spin(seconds):
        rclpy.spin_once(node, timeout_sec=seconds)

    def snapshot():
        now, ros = time.monotonic(), node.get_clock().now().nanoseconds/1e9
        ages = [now-latest['actual_received'], now-latest['reference_received'],
                ros-latest['actual_stamp'], ros-latest['reference_stamp']]
        return dict(time=now, q=list(latest['q']), reference=list(latest['reference']),
                    both_arms=list(latest['both_arms']), ages=ages,
                    actual_stamp=latest['actual_stamp'], reference_stamp=latest['reference_stamp'])

    def observe(seconds, phase, anchor=None):
        rows, seen = [], None
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            spin(.01)
            row = snapshot()
            if any(not 0 <= age <= .25 for age in row['ages']):
                raise RuntimeError('Feedback lost; physical stop NOT confirmed')
            if seen == (row['actual_stamp'], row['reference_stamp']):
                continue
            if seen and (row['actual_stamp'] <= seen[0] or row['reference_stamp'] <= seen[1]):
                continue
            seen = row['actual_stamp'], row['reference_stamp']
            log(dict(event=phase, **{k:v for k,v in row.items() if k != 'time'}))
            rows.append(row)
            if anchor and (max(abs(a-b) for a,b in zip(row['q'],anchor['q'])) > .001 or
                           max(abs(a-b) for a,b in zip(row['reference'],anchor['reference'])) > .001):
                raise RuntimeError('Cancel transition moved beyond diagnostic bounds; no further commands allowed')
        return rows

    def other_sources():
        publishers = node.get_publishers_info_by_topic('/right_joint_trajectory_controller/joint_trajectory')
        clients = []
        for name, namespace in node.get_node_names_and_namespaces():
            if name == node.get_name() and namespace == node.get_namespace():
                continue
            if any(service == action + '/_action/send_goal'
                   for service, _ in node.get_client_names_and_types_by_node(name, namespace)):
                clients.append(namespace.rstrip('/') + '/' + name)
        log(dict(event='ownership', publishers=len(publishers), clients=clients, active_goals=len(active)))
        return bool(publishers or clients or active)

    transport = JtcExitTransport(handle=None, client=None, names=names,
        snapshot=lambda: None, spin=spin, log=log, alert=print, authorized=args.execute)
    try:
        maps = [p for p in Path('/proc').iterdir() if p.name.isdigit()
                and (p / 'comm').exists() and (p / 'comm').read_text().strip() == 'ros2_control_no']
        # The explicit loaded-library check avoids using this test on the old integral driver.
        expected = str(ROOT / 'generated/vendor_control_compat_20261022/install/openarm_hardware/lib/libopenarm_hardware.so')
        matches = [p for p in maps if expected in (p / 'maps').read_text()]
        if len(maps) != 1 or len(matches) != 1:
            raise RuntimeError('Expected exactly the reviewed historical compatibility driver')
        log(dict(event='driver_verified', pid=int(matches[0].name), library=expected))
        end = time.monotonic() + 5
        while not all(key in latest for key in ['q', 'reference', 'actual_stamp', 'reference_stamp']):
            if time.monotonic() > end:
                raise TimeoutError('Initial feedback unavailable')
            spin(.02)
        rows = observe(3., 'baseline')
        target = review(rows, other_sources=other_sources())
        log(dict(event='preflight_passed', reference=target, execution_authorized=args.execute))
        if not args.execute:
            print('Read-only preflight passed; no commands sent')
            return 0
        client = ActionClient(node, FollowJointTrajectory, action)
        if not client.wait_for_server(timeout_sec=2.):
            raise RuntimeError('JTC unavailable')
        deadline = time.monotonic() + .25
        while True:
            spin(.01)
            fresh = snapshot()
            if (fresh['actual_stamp'] > rows[-1]['actual_stamp'] and
                    fresh['reference_stamp'] > rows[-1]['reference_stamp']):
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('No new paired feedback before goal; no command sent')
        review([*rows, fresh], other_sources=other_sources())
        handle = transport._wait(client.send_goal_async(constant_reference_goal(names, target)), 2.)
        transport.handle, transport.client = handle, client
        if not handle.accepted:
            raise RuntimeError('Constant goal rejected')
        log(dict(event='goal_accepted', uuid=goal_uuid_values(handle.goal_id.uuid), reference=target))
        observe(.5, 'constant_active', anchor=rows[-1])
        if transport.status(1.) != 'active':
            raise RuntimeError('Goal finished before cancel; no substitute experiment')
        anchor = snapshot()
        transport.cancel(1.)
        terminal = transport.wait_terminal(2.)
        if terminal != 'canceled':
            raise RuntimeError('CANCELED not confirmed; no hold replacement sent')
        post = observe(10.2, 'post_cancel', anchor=anchor)
        if len(post) < 100 or post[-1]['time']-post[0]['time'] < 10.:
            raise RuntimeError('Insufficient post-cancel observation')
        log(dict(event='near_hanging_cancel_observed_only', terminal=terminal,
                 max_actual_delta_rad=max(abs(a-b) for r in post for a,b in zip(r['q'],anchor['q'])),
                 max_reference_delta_rad=max(abs(a-b) for r in post for a,b in zip(r['reference'],anchor['reference'])),
                 raised_load_support_validated=False, saved_plan_execution_unlocked=False))
        print('CANCELED observed and 10 seconds recorded; no raised-posture or motion authorization inferred')
        return 0
    except Exception as exc:
        log(dict(event='failed', error=str(exc), physical_stop_confirmed=False))
        if handle is not None and handle.accepted and terminal is None:
            try:
                transport.cancel(1.)
                log(dict(event='cleanup_terminal', status=transport.wait_terminal(2.)))
            except Exception as cleanup:
                log(dict(event='cleanup_unconfirmed', error=str(cleanup)))
        print('CHECK FAILED: ' + str(exc))
        return 2
    finally:
        node.destroy_node()
        rclpy.shutdown()
        stream.close()


if __name__ == '__main__':
    raise SystemExit(main())
