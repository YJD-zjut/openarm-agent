#!/usr/bin/env python3
"""One approved right-arm activation; observe CAN without transmitting raw frames."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import struct
import threading
import time

import rclpy
from controller_manager_msgs.srv import ListControllers, ListHardwareComponents, SetHardwareComponentState


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--activate-right', action='store_true', required=True)
    parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = root / ('logs/vendor_adapter_hold_' + time.strftime('%Y%m%d_%H%M%S'))
    out.mkdir(exist_ok=False)
    manifest = json.loads((root / 'generated/vendor_adapter_staging_20261023_guarded/manifest.json').read_text())
    assert hashlib.sha256(Path(manifest['library']).read_bytes()).hexdigest() == manifest['library_sha256']
    mapped = []
    for maps in Path('/proc').glob('[0-9]*/maps'):
        try:
            paths = sorted({line.split()[-1] for line in maps.read_text().splitlines() if 'libopenarm_hardware.so' in line})
            if paths:
                mapped.append({'pid': int(maps.parent.name), 'libraries': paths})
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    assert len(mapped) == 1 and mapped[0]['libraries'] == [manifest['library']], mapped
    bus = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
    bus.bind(('can0',))
    bus.settimeout(0.1)
    stop = threading.Event()
    records = []
    started = time.monotonic()
    phase = ['before_configure']
    log = (out / 'can.jsonl').open('x', buffering=1)

    def receive():
        while not stop.is_set():
            try:
                packet = bus.recv(72)
            except socket.timeout:
                continue
            can_id, length = struct.unpack_from('=IB', packet)
            data = packet[8:8 + length]
            row = {'t': time.monotonic() - started, 'phase': phase[0],
                   'id': can_id, 'data': data.hex()}
            if 0x11 <= can_id <= 0x18 and len(data) == 8:
                row['actual_q_rad'] = int.from_bytes(data[1:3], 'big') * 25.0 / 65535 - 12.5
            elif 1 <= can_id <= 8 and len(data) == 8 and data[:7] != b'\xff' * 7:
                row['command_q_rad'] = int.from_bytes(data[:2], 'big') * 25.0 / 65535 - 12.5
            records.append(row)
            log.write(json.dumps(row) + '\n')

    worker = threading.Thread(target=receive)
    worker.start()
    rclpy.init()
    node = rclpy.create_node('validate_vendor_adapter_hold')
    result = {'runtime': mapped, 'activation_requested': False,
              'raw_socket_transmissions': 0, 'output': str(out)}

    def call(kind, name, request=None):
        client = node.create_client(kind, '/controller_manager/' + name)
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError(name + ' unavailable')
        future = client.call_async(request or kind.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=10)
        if not future.done() or future.result() is None:
            raise RuntimeError(name + ' timeout; do not retry activation')
        return future.result()

    def states():
        return {x.name: x.state.label for x in call(ListHardwareComponents, 'list_hardware_components').component}

    def transition(label):
        request = SetHardwareComponentState.Request()
        request.name = 'openarm_right_hardware_interface'
        request.target_state.label = label
        response = call(SetHardwareComponentState, 'set_hardware_component_state', request)
        if not response.ok or response.state.label != label:
            raise RuntimeError('Right transition failed: ' + str(response))

    try:
        initial = states()
        assert initial == {'openarm_left_hardware_interface': 'unconfigured', 'openarm_right_hardware_interface': 'unconfigured'}, initial
        assert not call(ListControllers, 'list_controllers').controller
        phase[0] = 'configure_queries_only'
        transition('inactive')
        time.sleep(0.2)
        baseline = {}
        for row in list(records):
            if 'actual_q_rad' in row:
                baseline[row['id']] = row
        assert set(baseline) == set(range(0x11, 0x19)), 'Missing pre-enable feedback'
        assert all(time.monotonic() - started - r['t'] < 2 for r in baseline.values()), 'Old pre-enable feedback'
        assert all(abs(baseline[i]['actual_q_rad']) < 0.5 for i in range(0x11, 0x18)), 'Outside reviewed hanging start envelope'
        result['baseline_q_rad'] = {str(i): row['actual_q_rad'] for i, row in baseline.items()}
        # Configuration should produce refresh only, never enable or an MIT target.
        assert not any(1 <= r['id'] <= 8 for r in records), 'Motor command observed before activation'
        phase[0] = 'activate_current_pose_hold'
        result['activation_requested'] = True
        transition('active')
        phase[0] = 'hold_observation'
        observation_start = time.monotonic() - started
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
        final = states()
        assert final['openarm_left_hardware_interface'] == 'unconfigured'
        assert final['openarm_right_hardware_interface'] == 'active'
        result['final_states'] = final
        stats = {}
        for i in range(0x11, 0x18):
            samples = [r for r in records if r['id'] == i and 'actual_q_rad' in r and r['t'] >= observation_start]
            assert len(samples) >= 10, 'Missing hold feedback'
            values = [r['actual_q_rad'] for r in samples]
            early = [r['actual_q_rad'] for r in samples if r['t'] <= observation_start + 2]
            late = [r['actual_q_rad'] for r in samples if r['t'] >= observation_start + 10]
            assert early and late
            maximum_gap = max(b['t'] - a['t'] for a, b in zip(samples, samples[1:]))
            stats[str(i)] = {'samples': len(samples), 'span_rad': max(values) - min(values),
                             'mean_drift_rad': sum(late) / len(late) - sum(early) / len(early),
                             'max_gap_sec': maximum_gap,
                             'max_change_from_baseline_rad': max(abs(q - baseline[i]['actual_q_rad']) for q in values)}
        result['joint_statistics'] = stats
        result['hold_feedback_gate_passed'] = all(s['span_rad'] <= 0.01 and abs(s['mean_drift_rad']) <= 0.003 and s['max_gap_sec'] <= 0.2 and s['max_change_from_baseline_rad'] <= 0.03 for s in stats.values())
        result['physical_stability_confirmed'] = False
        result['note'] = 'Driver remains active at its current hold target; observer exit does not deactivate motors.'
    except Exception as error:
        result['error'] = str(error)
        result['hold_feedback_gate_passed'] = False
        result['note'] = 'No automatic disable, retry, target change, or driver shutdown. Inspect controller state before further action.'
        raise
    finally:
        stop.set()
        worker.join(timeout=1)
        bus.close()
        log.close()
        (out / 'result.json').write_text(json.dumps(result, indent=2))
        node.destroy_node()
        rclpy.shutdown()
        print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
