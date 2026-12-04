"""One supported low-pose deactivation; no stop, restart or CAN parameter writes."""
import hashlib
import json
from pathlib import Path
import socket
import struct
import sys
import threading
import time

import rclpy
from controller_manager_msgs.srv import ListHardwareComponents, SetHardwareComponentState

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics


def main():
    output = ROOT/'logs/encoder_low_deactivation_20261109_01'
    output.mkdir(exist_ok=False)
    manifest = json.loads((ROOT/'generated/stage3_j2_j3_gain_interface_v4_20261109/staging/manifest.json').read_text())
    assert hashlib.sha256(Path(manifest['library']).read_bytes()).hexdigest() == manifest['library_sha256']
    assert manifest['library'] in Path('/proc/15708/maps').read_text()
    baseline = json.loads((ROOT/'results/mit_diagnosis_20261109/encoder_readiness_review/current_after_parking.json').read_text())
    rclpy.init()
    node = rclpy.create_node('encoder_low_deactivation_once')
    rows, errors = [], []
    lock, done = threading.Lock(), threading.Event()
    result = dict(completed=False, deactivation_requested=False, disabled_stationary_verified=False,
                  automatic_retry=False, driver_stop_requested=False)
    raw = (output/'raw_can.jsonl').open('x', buffering=1)

    def receive():
        try:
            with socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as bus:
                bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FD_FRAMES, 1)
                bus.bind(('can0',)); bus.settimeout(.02)
                while not done.is_set():
                    try: packet = bus.recv(72)
                    except socket.timeout: continue
                    ident, size = struct.unpack_from('=IB', packet)
                    row = dict(t=time.monotonic(), id=ident & 0x1fffffff, data=packet[8:8+size].hex())
                    raw.write(json.dumps(row)+'\n')
                    with lock: rows.append(row)
        except Exception as exc:
            errors.append(str(exc))

    def snapshot(seconds, state):
        with lock: data = list(rows)
        assert not errors, errors
        now = time.monotonic(); actual = []
        for j in range(1,9):
            subset = [r for r in data if r['id']==16+j and now-seconds <= r['t'] <= now
                      and len(bytes.fromhex(r['data']))==8 and bytes.fromhex(r['data'])[0]&15==j]
            assert len(subset)>=20 and now-subset[-1]['t']<.1, ('missing_feedback',j)
            payload = [bytes.fromhex(r['data']) for r in subset]
            assert {d[0]>>4 for d in payload} == {state}, ('unexpected_state',j)
            codes = [int.from_bytes(d[1:3],'big') for d in payload]
            assert (max(codes)-min(codes))*25/65535 < .003, ('not_stationary',j)
            actual.append(codes[-1]*25/65535-12.5)
        return actual, data

    def call(kind, name, request):
        client = node.create_client(kind, '/controller_manager/'+name)
        assert client.wait_for_service(timeout_sec=5), name
        future = client.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
        assert future.done() and future.result() is not None, name
        return future.result()

    thread = threading.Thread(target=receive, daemon=True); thread.start()
    try:
        time.sleep(3)
        actual, data = snapshot(1, 1)
        assert max(abs(a-b) for a,b in zip(actual[:7],baseline['actual_rad'])) < .003
        assert all(abs(q)<b for q,b in zip(actual[:7],[.4,.4,.6,.4,1.5,.6,1.]))
        kin = SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        assert kin.within_limits(actual[:7], margin=.02) and kin.forward(actual[:7])[2,3]<.25
        for j in range(1,8):
            c = [r for r in data if r['id']==j]
            assert c and time.monotonic()-c[-1]['t']<.1
            assert int.from_bytes(bytes.fromhex(c[-1]['data'])[:2],'big')==baseline['reference_codes'][j-1]
        states = call(ListHardwareComponents,'list_hardware_components',ListHardwareComponents.Request())
        assert {c.name:c.state.label for c in states.component} == {'openarm_right_hardware_interface':'active','openarm_left_hardware_interface':'unconfigured'}
        result['pre_deactivation_actual_rad'] = actual
        request = SetHardwareComponentState.Request()
        request.name = 'openarm_right_hardware_interface'; request.target_state.label='inactive'
        result['deactivation_requested']=True
        response = call(SetHardwareComponentState,'set_hardware_component_state',request)
        assert response.ok and response.state.label=='inactive', str(response)
        time.sleep(2)
        actual, _ = snapshot(1,0)
        result.update(completed=True, disabled_stationary_verified=True, final_actual_rad=actual)
    except Exception as exc:
        result['fault'] = str(exc)
    finally:
        done.set(); thread.join(1); raw.close()
        (output/'outcome.json').write_text(json.dumps(result,indent=2)+'\n')
        node.destroy_node(); rclpy.shutdown()
        print(json.dumps(result,indent=2))
    return 0 if result['completed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
