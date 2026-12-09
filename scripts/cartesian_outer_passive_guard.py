#!/usr/bin/env python3
"""ROS heartbeat adapter to the existing independent CAN receiver. Zero CAN sends.
Receiver retains existing timing/speed gates, kernel timestamps and deferred GC.
"""
import argparse
import json
import time
from pathlib import Path
import rclpy
from std_msgs.msg import Float64MultiArray
from left_can_receiver_process import Receiver


def check_snapshot(snapshot, now):
    """Return unchanged readiness gates and retained wire positions."""
    ok = snapshot['fault'] is None and 0 <= now-snapshot['snapshot_t'] <= .1
    references = []
    for joint in range(1, 8):
        state = snapshot['latest'].get(f'actual_{joint}')
        command = snapshot['latest'].get(f'command_{joint}')
        ok = ok and state is not None and command is not None
        if state and command:
            ok = (ok and 0 <= now-state[0] < .1 and 0 <= now-command[0] < .1
                  and state[1]['state'] == 1
                  and abs(command[1]['q']-state[1]['q']) <= .08)
            references.append(command[1]['q'])
        else:
            references.append(0.)
    return bool(ok), references


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--side', choices=['right', 'left'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False, parents=True)
    receiver = Receiver(args.output/'receiver', bus='can0' if args.side == 'right' else 'can1')
    rclpy.init()
    node = rclpy.create_node('cartesian_outer_passive_guard')
    publisher = node.create_publisher(Float64MultiArray, f'/{args.side}_cartesian_passive_guard', 1)
    start = previous = time.monotonic()
    fault = None
    final_snapshot = None
    cleanup_errors = []
    critical = (args.output/'critical_events.jsonl').open('x', buffering=1)
    reported = False
    try:
        while rclpy.ok() and time.monotonic()-start < 145:
            now = time.monotonic()
            if now-previous > .06:
                fault = fault or {'reason': 'Existing 60ms parent scheduling gate'}
            previous = now
            references = [0.]*7
            try:
                final_snapshot = receiver.snapshot()
                ok, references = check_snapshot(final_snapshot, time.monotonic())
                fault = fault or final_snapshot['fault']
            except RuntimeError as error:
                ok = False
                # Existing bounded initial acquisition; no motion publisher may
                # start until the full stream has actually become ready.
                if now-start > .5:
                    fault = fault or {'reason': str(error)}
            if fault and not reported:
                critical.write(json.dumps({'t': now, 'fault': fault, 'snapshot': final_snapshot})+'\n')
                print(json.dumps({'guard_fault': fault}), flush=True)
                reported = True
            publisher.publish(Float64MultiArray(data=[float(ok and not fault), now, *references]))
            if ok and not fault and not (args.output/'ready.json').exists():
                ready=args.output/'ready.pending'
                ready.write_text(json.dumps({'ready_unix_ns':time.time_ns(),'snapshot_t':final_snapshot['snapshot_t']}))
                ready.replace(args.output/'ready.json')
            rclpy.spin_once(node, timeout_sec=0)
            time.sleep(.01)
    except KeyboardInterrupt:
        pass
    finally:
        # Save child CAN evidence BEFORE any potentially invalid ROS operation.
        try:
            receiver.close()
        except Exception as error:
            cleanup_errors.append(repr(error))
        critical.close()
        (args.output/'outcome.json').write_text(json.dumps({
            'fault': fault, 'CAN_sends': 0, 'side': args.side,
            'raw_can': str(args.output/'receiver/raw_can.jsonl'),
            'final_snapshot': final_snapshot,
            'receiver_separate_process': True,
        }, indent=2)+'\n')
        try:
            if rclpy.ok():
                publisher.publish(Float64MultiArray(data=[0., time.monotonic(), *([0.]*7)]))
            node.destroy_node()
            if rclpy.ok():
                rclpy.shutdown()
        except Exception as error:
            cleanup_errors.append(repr(error))
        (args.output/'cleanup.json').write_text(json.dumps({'errors': cleanup_errors}, indent=2)+'\n')


if __name__ == '__main__':
    main()
